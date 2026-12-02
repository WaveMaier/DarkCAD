//! Configuration of the gateway.
//!
//! Every setting is a field of [`GatewayConfig`] with a default; a program that links the library
//! fills the fields itself. Ten of them can also be set from the environment, the ones a start
//! of the gateway really sets that way: `service_program`, `service_args`, `core_program`,
//! `core_args`, `app_secret`, `port`, `static_dir`, `additional_origins`,
//! `heartbeat_interval_ms` and `service_restart_backoff_ms`.
//! The variable of such a setting is the product prefix followed by the field name in upper case
//! (`port` is read from `<prefix>PORT`). The environment is read in this module only:
//! [`GatewayConfig::from_env`] reads all ten for the gateway program,
//! [`GatewayConfig::unbundled`] the five an app without a bundle needs.

use std::env::VarError;
use std::path::PathBuf;
use std::str::FromStr;
use std::time::Duration;

use thiserror::Error;

use crate::darkcad::{ENV_PREFIX, SERVICE};
use crate::session::random_token;

/// Every setting of the gateway. It has no `Debug` on purpose: it holds the app secret.
#[derive(Clone)]
pub struct GatewayConfig {
    /// Required. The program started as the background service. The gateway reads its frames
    /// from the program's stdout and keeps its stdin open; a closed stdin tells it to exit.
    pub service_program: PathBuf,
    /// The arguments of the service program. In the environment: one argument per line.
    /// Default: none.
    pub service_args: Vec<String>,
    /// The program called once for every command, query and file of the interface. Default: the
    /// service program.
    pub core_program: PathBuf,
    /// The arguments that come before the fixed command line of such a call. In the
    /// environment: one argument per line. Default: none.
    pub core_args: Vec<String>,
    /// Milliseconds one call of the core may take before it is ended. Default 660000: making
    /// the outputs of a large model takes minutes.
    pub core_call_timeout_ms: u64,
    /// Largest file in bytes the interface may add to a project. Default 20971520 (20 MiB).
    pub max_added_file_bytes: usize,
    /// Required. The secret the app gives only to its own window. `GET /api/v1/session` answers
    /// only a request that carries it; without it nobody gets a session.
    pub app_secret: String,
    /// TCP port on the loopback interface. 0 lets the system pick a free one. Default 0.
    pub port: u16,
    /// Directory of the built frontend, served with a fallback to its `index.html`.
    /// Default: none, the gateway serves no static files.
    pub static_dir: Option<PathBuf>,
    /// Origins that may open the WebSocket and send commands in addition to the gateway's own
    /// origin, for example the frontend's development server. Each as scheme, host and port
    /// without a path. In the environment: one origin per line. Default: none, only a page the
    /// gateway served itself is accepted.
    pub additional_origins: Vec<String>,
    /// Largest payload of one state in bytes. A larger one is reported to its subscribers as too
    /// large instead of being sent or cut. Sent to the client in the Welcome. Default 262144.
    pub max_state_full_bytes: u32,
    /// Milliseconds between two heartbeats to a client. Sent to the client in the Welcome.
    /// Default 15000.
    pub heartbeat_interval_ms: u32,
    /// Heartbeats a client may leave unanswered before its connection is closed. Together with
    /// the interval this is the liveness window, which also bounds how long one send to a client
    /// may block. Sent to the client in the Welcome. Default 2.
    pub stale_after_missed_heartbeats: u32,
    /// Milliseconds the client waits before it unsubscribes a topic nobody shows any more.
    /// Only sent to the client in the Welcome. Default 2000.
    pub unsubscribe_grace_ms: u32,
    /// Milliseconds a new WebSocket connection has for its Hello. Default 5000.
    pub handshake_timeout_ms: u64,
    /// WebSocket connections served at the same time. Default 16.
    pub max_clients: usize,
    /// Largest message a client may send in bytes: one WebSocket message or one command body.
    /// Default 4096.
    pub max_client_frame_bytes: usize,
    /// Accepted distance in milliseconds between a command's `issued_at_unix_ns` and the time
    /// the gateway receives it. Default 30000, the default liveness window.
    pub command_time_window_ms: u64,
    /// Sessions kept at the same time; a further one replaces the oldest. Default 64.
    pub max_sessions: usize,
    /// Milliseconds a session stays valid after its last use. Default 43200000 (12 hours).
    pub session_ttl_ms: u64,
    /// Milliseconds a started service has for its Hello. Default 10000.
    pub service_hello_timeout_ms: u64,
    /// Milliseconds before a lost service is started again, multiplied by the number of its
    /// failures within `service_failure_window_ms`. Default 500.
    pub service_restart_backoff_ms: u64,
    /// Failures of the service within `service_failure_window_ms` after which the gateway stops
    /// restarting it and keeps the reason. Default 5.
    pub service_max_failures: usize,
    /// Milliseconds in which the failures of the service are counted. Default 60000.
    pub service_failure_window_ms: u64,
    /// Milliseconds the service gets to exit after its stdin was closed, before it is killed.
    /// Default 2000.
    pub service_shutdown_grace_ms: u64,
}

/// A setting the gateway cannot run with, named by its environment variable or, if it has none,
/// by its field.
#[derive(Debug, Error, PartialEq, Eq)]
pub enum ConfigError {
    #[error("{0} is required")]
    Missing(String),
    #[error("invalid {key}: {value}")]
    Invalid { key: String, value: String },
}

/// The environment variable of a setting that has one.
fn var_name(setting: &str) -> String {
    format!("{ENV_PREFIX}{}", setting.to_ascii_uppercase())
}

/// The environment variable of the app secret; the gateway keeps it away from the service.
pub(crate) fn app_secret_var() -> String {
    var_name("app_secret")
}

/// Reads the settings named after the given fields; a missing variable keeps the field's value.
macro_rules! read {
    ($env:expr => $config:ident: $($field:ident),+ $(,)?) => {
        $( $config.$field = $env.parsed(stringify!($field), $config.$field)?; )+
    };
}

/// The first of the given fields that is zero, as its name.
macro_rules! first_zero {
    ($config:ident: $($field:ident),+ $(,)?) => {
        [$( (stringify!($field), $config.$field == 0) ),+]
            .into_iter()
            .find_map(|(setting, zero)| zero.then_some(setting))
    };
}

impl GatewayConfig {
    /// A configuration with every default; the three arguments have none.
    pub fn new(service_program: PathBuf, service_args: Vec<String>, app_secret: String) -> Self {
        Self {
            core_program: service_program.clone(),
            core_args: Vec::new(),
            core_call_timeout_ms: 660_000,
            max_added_file_bytes: 20 * 1024 * 1024,
            service_program,
            service_args,
            app_secret,
            port: 0,
            static_dir: None,
            additional_origins: Vec::new(),
            max_state_full_bytes: 262_144,
            heartbeat_interval_ms: 15_000,
            stale_after_missed_heartbeats: 2,
            unsubscribe_grace_ms: 2_000,
            handshake_timeout_ms: 5_000,
            max_clients: 16,
            max_client_frame_bytes: 4_096,
            command_time_window_ms: 30_000,
            max_sessions: 64,
            session_ttl_ms: 12 * 3600 * 1000,
            service_hello_timeout_ms: 10_000,
            service_restart_backoff_ms: 500,
            service_max_failures: 5,
            service_failure_window_ms: 60_000,
            service_shutdown_grace_ms: 2_000,
        }
    }

    /// The configuration of the gateway program: the ten settings that have an environment
    /// variable come from the environment, everything else is the default.
    pub fn from_env() -> Result<Self, ConfigError> {
        Self::from_lookup(|name| std::env::var(name))
    }

    /// The configuration of an app that is started without a bundle (development, tests): the
    /// service program, the program of the core, their arguments and the frontend directory
    /// come from the environment (`SERVICE_PROGRAM`, `SERVICE_ARGS`, `CORE_PROGRAM`,
    /// `CORE_ARGS`, `STATIC_DIR`); everything else is the default; the
    /// app secret is made new from the operating system's random source.
    pub fn unbundled() -> Result<Self, ConfigError> {
        Self::unbundled_from_lookup(|name| std::env::var(name))
    }

    /// The configuration of an app that brings everything along: the program of the core and
    /// the directory of the built frontend, both from its own bundle. Nothing comes from the
    /// environment; the app secret is made new from the operating system's random source.
    pub fn bundled(core_program: PathBuf, static_dir: PathBuf) -> Self {
        let mut config = Self::new(core_program, vec![SERVICE.to_owned()], random_token(32));
        config.static_dir = Some(static_dir);
        config
    }

    fn from_lookup(lookup: impl Fn(&str) -> Result<String, VarError>) -> Result<Self, ConfigError> {
        let env = Env(lookup);
        let mut config = Self::with_service(&env, env.required("app_secret")?)?;
        config.additional_origins = env.lines("additional_origins")?;
        read!(env => config: port, heartbeat_interval_ms, service_restart_backoff_ms);
        config.validate()?;
        Ok(config)
    }

    fn unbundled_from_lookup(
        lookup: impl Fn(&str) -> Result<String, VarError>,
    ) -> Result<Self, ConfigError> {
        let config = Self::with_service(&Env(lookup), random_token(32))?;
        config.validate()?;
        Ok(config)
    }

    /// What both ways of reading the environment share: the service program, the program of the
    /// core, their arguments and the frontend directory. Everything else is the default.
    fn with_service<F>(env: &Env<F>, app_secret: String) -> Result<Self, ConfigError>
    where
        F: Fn(&str) -> Result<String, VarError>,
    {
        let mut config = Self::new(
            PathBuf::from(env.required("service_program")?),
            env.lines("service_args")?,
            app_secret,
        );
        config.static_dir = env.text("static_dir")?.map(PathBuf::from);
        if let Some(program) = env.text("core_program")? {
            config.core_program = PathBuf::from(program);
        }
        config.core_args = env.lines("core_args")?;
        Ok(config)
    }

    /// Refuses a configuration the gateway cannot run with: a missing service program or app
    /// secret, an additional origin no browser would send, or a zero where zero would switch a
    /// bound off.
    pub(crate) fn validate(&self) -> Result<(), ConfigError> {
        if self.service_program.as_os_str().is_empty() {
            return Err(ConfigError::Missing(var_name("service_program")));
        }
        if self.app_secret.is_empty() {
            return Err(ConfigError::Missing(app_secret_var()));
        }
        if let Some(origin) = self.additional_origins.iter().find(|o| !is_origin(o)) {
            return Err(ConfigError::Invalid {
                key: var_name("additional_origins"),
                value: origin.clone(),
            });
        }
        if self.heartbeat_interval_ms == 0 {
            return Err(ConfigError::Invalid {
                key: var_name("heartbeat_interval_ms"),
                value: "0".to_owned(),
            });
        }
        // None of these has an environment variable, so the error names the field.
        let zero = first_zero!(self:
            max_state_full_bytes,
            stale_after_missed_heartbeats,
            handshake_timeout_ms,
            max_clients,
            max_client_frame_bytes,
            command_time_window_ms,
            max_sessions,
            session_ttl_ms,
            service_hello_timeout_ms,
            service_max_failures,
            service_failure_window_ms,
        );
        match zero {
            Some(field) => Err(ConfigError::Invalid {
                key: field.to_owned(),
                value: "0".to_owned(),
            }),
            None => Ok(()),
        }
    }

    pub(crate) fn heartbeat_interval(&self) -> Duration {
        Duration::from_millis(u64::from(self.heartbeat_interval_ms))
    }

    /// How long a client may leave heartbeats unanswered and how long one send to it may block:
    /// the heartbeat interval times the missed heartbeats.
    pub(crate) fn liveness_window(&self) -> Duration {
        self.heartbeat_interval() * self.stale_after_missed_heartbeats
    }
}

/// An origin as a browser sends it: scheme and authority, nothing after them. Anything else in
/// the allowlist would never match and so be a setting without effect.
fn is_origin(origin: &str) -> bool {
    ["http://", "https://"]
        .iter()
        .filter_map(|scheme| origin.strip_prefix(scheme))
        .any(|authority| {
            !authority.is_empty() && !authority.contains(|c: char| c == '/' || c.is_whitespace())
        })
}

/// The environment behind a lookup function, so the parsing can be tested without touching the
/// process environment.
struct Env<F>(F);

impl<F: Fn(&str) -> Result<String, VarError>> Env<F> {
    fn text(&self, setting: &str) -> Result<Option<String>, ConfigError> {
        let key = var_name(setting);
        match (self.0)(&key) {
            Ok(value) => Ok(Some(value)),
            Err(VarError::NotPresent) => Ok(None),
            Err(VarError::NotUnicode(_)) => Err(ConfigError::Invalid {
                key,
                value: "not valid unicode".to_owned(),
            }),
        }
    }

    /// A list setting: one entry per line, empty lines skipped.
    fn lines(&self, setting: &str) -> Result<Vec<String>, ConfigError> {
        let text = self.text(setting)?.unwrap_or_default();
        Ok(text
            .lines()
            .filter(|line| !line.trim().is_empty())
            .map(str::to_owned)
            .collect())
    }

    fn required(&self, setting: &str) -> Result<String, ConfigError> {
        self.text(setting)?
            .ok_or_else(|| ConfigError::Missing(var_name(setting)))
    }

    fn parsed<T: FromStr>(&self, setting: &str, default: T) -> Result<T, ConfigError> {
        match self.text(setting)? {
            None => Ok(default),
            Some(value) => value.trim().parse().map_err(|_| ConfigError::Invalid {
                key: var_name(setting),
                value,
            }),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;
    use std::collections::{BTreeSet, HashMap};

    /// An environment for a test: it holds the variables of the given settings and notes every
    /// variable it is asked for.
    struct TestEnv {
        vars: HashMap<String, String>,
        asked: RefCell<BTreeSet<String>>,
    }

    impl TestEnv {
        fn of(settings: &[(&str, &str)]) -> Self {
            Self {
                vars: settings
                    .iter()
                    .map(|(setting, value)| (var_name(setting), (*value).to_owned()))
                    .collect(),
                asked: RefCell::default(),
            }
        }

        fn lookup(&self, name: &str) -> Result<String, VarError> {
            self.asked.borrow_mut().insert(name.to_owned());
            self.vars.get(name).cloned().ok_or(VarError::NotPresent)
        }

        fn read(&self) -> Result<GatewayConfig, ConfigError> {
            GatewayConfig::from_lookup(|name| self.lookup(name))
        }

        fn read_unbundled(&self) -> Result<GatewayConfig, ConfigError> {
            GatewayConfig::unbundled_from_lookup(|name| self.lookup(name))
        }
    }

    fn from(settings: &[(&str, &str)]) -> Result<GatewayConfig, ConfigError> {
        TestEnv::of(settings).read()
    }

    fn variables(settings: &[&str]) -> BTreeSet<String> {
        settings.iter().map(|setting| var_name(setting)).collect()
    }

    const REQUIRED: [(&str, &str); 2] = [("service_program", "/opt/service"), ("app_secret", "s")];

    /// Every setting that has an environment variable, with a value that is not its default.
    const ALL: [(&str, &str); 10] = [
        ("service_program", "/opt/service"),
        ("service_args", "reporter\n--root\n/with space/dir"),
        ("core_program", "/opt/core"),
        ("core_args", "-m\ncore"),
        ("app_secret", "s"),
        ("port", "8123"),
        ("static_dir", "/srv/app"),
        (
            "additional_origins",
            "http://127.0.0.1:5173\nhttps://dev.example\n",
        ),
        ("heartbeat_interval_ms", "250"),
        ("service_restart_backoff_ms", "40"),
    ];

    #[test]
    fn the_required_settings_alone_give_the_defaults() {
        let config = from(&REQUIRED).unwrap();
        assert_eq!(config.service_program, PathBuf::from("/opt/service"));
        assert!(config.service_args.is_empty() && config.static_dir.is_none());
        // Without a program of its own the core is the service program, called without more.
        assert_eq!(config.core_program, config.service_program);
        assert!(config.core_args.is_empty());
        assert!(config.additional_origins.is_empty());
        assert_eq!(config.port, 0);
        assert_eq!(config.max_state_full_bytes, 262_144);
        assert_eq!(config.liveness_window(), Duration::from_secs(30));
        assert_eq!(config.command_time_window_ms, 30_000);
    }

    #[test]
    fn exactly_the_ten_settings_of_the_environment_are_read_from_their_variables() {
        let env = TestEnv::of(&ALL);
        let config = env.read().unwrap();
        assert_eq!(config.service_program, PathBuf::from("/opt/service"));
        assert_eq!(
            config.service_args,
            ["reporter", "--root", "/with space/dir"]
        );
        assert_eq!(config.core_program, PathBuf::from("/opt/core"));
        assert_eq!(config.core_args, ["-m", "core"]);
        assert_eq!(config.app_secret, "s");
        assert_eq!(config.port, 8123);
        assert_eq!(config.static_dir, Some(PathBuf::from("/srv/app")));
        assert_eq!(
            config.additional_origins,
            ["http://127.0.0.1:5173", "https://dev.example"]
        );
        assert_eq!(config.heartbeat_interval_ms, 250);
        assert_eq!(config.service_restart_backoff_ms, 40);
        // It asked the environment for these ten and for nothing else.
        assert_eq!(env.asked.into_inner(), variables(&ALL.map(|(s, _)| s)));
    }

    /// Values that would be refused if they were read: a zero bound and no number at all.
    #[test]
    fn a_variable_of_a_setting_without_one_has_no_effect() {
        let mut settings = REQUIRED.to_vec();
        settings.extend([
            ("max_sessions", "1"),
            ("service_max_failures", "0"),
            ("max_clients", "many"),
        ]);
        let config = from(&settings).unwrap();
        assert_eq!(
            (
                config.max_sessions,
                config.service_max_failures,
                config.max_clients
            ),
            (64, 5, 16)
        );
    }

    #[test]
    fn an_unbundled_app_reads_only_its_service_and_its_frontend_from_the_environment() {
        let env = TestEnv::of(&ALL);
        let config = env.read_unbundled().unwrap();
        assert_eq!(config.service_program, PathBuf::from("/opt/service"));
        assert_eq!(
            config.service_args,
            ["reporter", "--root", "/with space/dir"]
        );
        assert_eq!(config.static_dir, Some(PathBuf::from("/srv/app")));
        // Everything else is the default, whatever the environment holds.
        assert!(config.additional_origins.is_empty());
        assert_eq!(
            (
                config.port,
                config.heartbeat_interval_ms,
                config.service_restart_backoff_ms
            ),
            (0, 15_000, 500)
        );
        // The secret is not the one of the environment: 32 random bytes, new at every start.
        assert_eq!(config.app_secret.len(), 64);
        assert!(config.app_secret.bytes().all(|b| b.is_ascii_hexdigit()));
        assert_ne!(env.read_unbundled().unwrap().app_secret, config.app_secret);
        assert_eq!(
            env.asked.into_inner(),
            variables(&[
                "service_program",
                "service_args",
                "core_program",
                "core_args",
                "static_dir"
            ])
        );
    }

    #[test]
    fn an_unbundled_app_needs_its_service_program() {
        let without = TestEnv::of(&[("static_dir", "/srv/app")]);
        assert_eq!(
            without.read_unbundled().err(),
            Some(ConfigError::Missing(var_name("service_program")))
        );
    }

    #[test]
    fn missing_and_invalid_variables_are_refused() {
        let missing = |setting| Some(ConfigError::Missing(var_name(setting)));
        assert_eq!(
            from(&[("app_secret", "s")]).err(),
            missing("service_program")
        );
        assert_eq!(
            from(&[("service_program", "p")]).err(),
            missing("app_secret")
        );
        let with = |setting, value| {
            let mut settings = REQUIRED.to_vec();
            settings.push((setting, value));
            from(&settings).err()
        };
        // An empty secret would match a request without the header.
        assert_eq!(with("app_secret", ""), missing("app_secret"));
        let invalid = |setting, value: &str| {
            Some(ConfigError::Invalid {
                key: var_name(setting),
                value: value.to_owned(),
            })
        };
        assert_eq!(with("port", "70000"), invalid("port", "70000"));
        let no_number = invalid("heartbeat_interval_ms", "often");
        assert_eq!(with("heartbeat_interval_ms", "often"), no_number);
        // An origin has a scheme and no path; anything else would never match a request.
        for origin in [
            "127.0.0.1:5173",
            "http://127.0.0.1:5173/",
            "http://",
            "http://a b",
            "*",
        ] {
            let refused = invalid("additional_origins", origin);
            assert_eq!(with("additional_origins", origin), refused, "{origin}");
        }
        // A zero that would switch a bound off is refused, a zero that is a value is not.
        let zero = invalid("heartbeat_interval_ms", "0");
        assert_eq!(with("heartbeat_interval_ms", "0"), zero);
        for setting in ["port", "service_restart_backoff_ms"] {
            assert_eq!(with(setting, "0"), None, "{setting}");
        }
    }

    /// A setting without a variable is set as a field; the error names it as that field.
    #[test]
    fn a_zero_that_would_switch_a_bound_off_is_refused() {
        let with = |change: fn(&mut GatewayConfig)| {
            let mut config = from(&REQUIRED).unwrap();
            change(&mut config);
            config.validate().err()
        };
        let refused = |field: &str| {
            Some(ConfigError::Invalid {
                key: field.to_owned(),
                value: "0".to_owned(),
            })
        };
        assert_eq!(
            with(|config| config.stale_after_missed_heartbeats = 0),
            refused("stale_after_missed_heartbeats")
        );
        assert_eq!(
            with(|config| config.max_state_full_bytes = 0),
            refused("max_state_full_bytes")
        );
        assert_eq!(
            with(|config| config.service_max_failures = 0),
            refused("service_max_failures")
        );
        assert_eq!(
            with(|config| config.session_ttl_ms = 0),
            refused("session_ttl_ms")
        );
        // Zero is a value where it switches nothing off.
        assert_eq!(with(|config| config.unsubscribe_grace_ms = 0), None);
    }

    #[test]
    fn the_variables_carry_the_product_prefix() {
        assert_eq!(var_name("port"), format!("{ENV_PREFIX}PORT"));
    }
}
