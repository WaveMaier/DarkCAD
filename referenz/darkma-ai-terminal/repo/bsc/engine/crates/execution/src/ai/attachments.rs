//! `AI-K12` (MD v3.2 §7.9, Dash's proto `AiAttachment`): a session's
//! attachments. The operator uploads a file (`bsc.ai.attachment.add`, its
//! bytes on the controller's standard input only); this owner checks it
//! (its media type admitted by the configuration and matched against its
//! first bytes, an image's size read from its header, a text UTF-8 without
//! control characters but line breaks and tabs, its size, the session's
//! images and the whole store within their bounds) and keeps it PENDING:
//! its bytes in a private file beside its versions, never a path in a
//! record. A prompt sends the session's pending attachments it names (they
//! become SENT, bound to the prompt's transcript item); the operator
//! removes one before (REMOVED); one not sent within
//! `BSC_AI_ATTACHMENT_PENDING_MS` lapses (EXPIRED). The bytes of a removed
//! or lapsed one are deleted. The harness hands a prompt's attachments to
//! the model; the gateway shows an image by its id.

use super::config::{ATTACHMENT_IMAGE_TYPES, AiConfig};
use super::schema::attachment as at;
use super::sessions::{self, Stored, change, latest, new_id};
use super::text::cut;
use super::{Receipt, Request, store};
use crate::sources::safe_id;
use darkbot_bsc_record::{Draft, RecordError, Value, decode};
use std::path::Path;

pub const ACTION_ADD: &str = "bsc.ai.attachment.add";
pub const ACTION_REMOVE: &str = "bsc.ai.attachment.remove";

const ATTACHMENTS: &str = "attachments";
const VERSIONS: &str = "v";
/// The file of an attachment's bytes beside its versions.
pub const BYTES: &str = "bytes";

/// What an attachment is.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Kind {
    Image,
    Text,
}

impl Kind {
    pub fn name(self) -> &'static str {
        match self {
            Kind::Image => "IMAGE",
            Kind::Text => "TEXT",
        }
    }

    fn parse(name: &str) -> Option<Self> {
        [Kind::Image, Kind::Text]
            .into_iter()
            .find(|k| k.name() == name)
    }
}

/// Where an attachment stands.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum State {
    Pending,
    Sent,
    Removed,
    Expired,
}

impl State {
    pub fn name(self) -> &'static str {
        match self {
            State::Pending => "PENDING",
            State::Sent => "SENT",
            State::Removed => "REMOVED",
            State::Expired => "EXPIRED",
        }
    }

    fn parse(name: &str) -> Option<Self> {
        [State::Pending, State::Sent, State::Removed, State::Expired]
            .into_iter()
            .find(|s| s.name() == name)
    }

    /// Its bytes are kept (it counts against the store).
    pub fn kept(self) -> bool {
        matches!(self, State::Pending | State::Sent)
    }
}

/// One attachment at its version.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Attachment {
    pub attachment_id: String,
    pub version: u64,
    pub session_id: String,
    pub name: String,
    pub media_type: String,
    pub kind: Kind,
    pub size_bytes: u64,
    pub sha256: [u8; 32],
    pub width_px: Option<u32>,
    pub height_px: Option<u32>,
    pub state: State,
    pub created_unix_ms: u64,
    pub changed_unix_ms: u64,
    pub transcript_seq: Option<u64>,
    pub upload_request_id: String,
    request_id: String,
    request_sha256: [u8; 32],
}

impl Attachment {
    /// When a pending one lapses; none: not pending.
    pub fn expires_unix_ms(&self, cfg: &AiConfig) -> Option<u64> {
        (self.state == State::Pending).then(|| {
            self.created_unix_ms
                .saturating_add(cfg.attachments.pending_ms)
        })
    }
}

impl Stored for Attachment {
    fn decode(bytes: &[u8]) -> Result<Self, String> {
        let e = |e: RecordError| e.to_string();
        let r = decode(&at::SCHEMA, bytes).map_err(e)?;
        let px = |tag| -> Result<Option<u32>, String> {
            r.opt_u64(tag)
                .map_err(e)?
                .map(|v| u32::try_from(v).map_err(|_| "a stored size in px".to_string()))
                .transpose()
        };
        Ok(Attachment {
            attachment_id: r.text(at::ATTACHMENT_ID).map_err(e)?.to_string(),
            version: r.u64(at::VERSION).map_err(e)?,
            session_id: r.text(at::SESSION_ID).map_err(e)?.to_string(),
            name: r.text(at::NAME).map_err(e)?.to_string(),
            media_type: r.text(at::MEDIA_TYPE).map_err(e)?.to_string(),
            kind: Kind::parse(r.text(at::KIND).map_err(e)?).ok_or("a stored attachment kind")?,
            size_bytes: r.u64(at::SIZE_BYTES).map_err(e)?,
            sha256: r.b256(at::SHA256).map_err(e)?,
            width_px: px(at::WIDTH_PX)?,
            height_px: px(at::HEIGHT_PX)?,
            state: State::parse(r.text(at::STATE).map_err(e)?)
                .ok_or("a stored attachment state")?,
            created_unix_ms: r.u64(at::CREATED_UNIX_MS).map_err(e)?,
            changed_unix_ms: r.u64(at::CHANGED_UNIX_MS).map_err(e)?,
            transcript_seq: r.opt_u64(at::TRANSCRIPT_SEQ).map_err(e)?,
            upload_request_id: r.text(at::UPLOAD_REQUEST_ID).map_err(e)?.to_string(),
            request_id: r.text(at::REQUEST_ID).map_err(e)?.to_string(),
            request_sha256: r.b256(at::REQUEST_SHA256).map_err(e)?,
        })
    }

    fn encode(&self) -> Result<Vec<u8>, String> {
        let mut d = Draft::new(&at::SCHEMA);
        d.set(at::ATTACHMENT_ID, self.attachment_id.as_str())
            .set(at::VERSION, self.version)
            .set(at::SESSION_ID, self.session_id.as_str())
            .set(at::NAME, self.name.as_str())
            .set(at::MEDIA_TYPE, self.media_type.as_str())
            .set(at::KIND, self.kind.name())
            .set(at::SIZE_BYTES, self.size_bytes)
            .set(at::SHA256, Value::B256(self.sha256))
            .set_opt(at::WIDTH_PX, self.width_px.map(u64::from))
            .set_opt(at::HEIGHT_PX, self.height_px.map(u64::from))
            .set(at::STATE, self.state.name())
            .set(at::CREATED_UNIX_MS, self.created_unix_ms)
            .set(at::CHANGED_UNIX_MS, self.changed_unix_ms)
            .set_opt(at::TRANSCRIPT_SEQ, self.transcript_seq)
            .set(at::UPLOAD_REQUEST_ID, self.upload_request_id.as_str())
            .set(at::REQUEST_ID, self.request_id.as_str())
            .set(at::REQUEST_SHA256, Value::B256(self.request_sha256));
        d.encode().map_err(|e| e.to_string())
    }

    fn version(&self) -> u64 {
        self.version
    }

    fn written_by(&self) -> (&str, &[u8; 32]) {
        (&self.request_id, &self.request_sha256)
    }

    fn stamped(mut self, version: u64, request_id: &str, sha256: [u8; 32]) -> Self {
        self.version = version;
        self.request_id = request_id.to_string();
        self.request_sha256 = sha256;
        self
    }
}

fn be16(b: &[u8], at: usize) -> Option<u32> {
    Some(u32::from(u16::from_be_bytes(
        b.get(at..at + 2)?.try_into().ok()?,
    )))
}

fn le16(b: &[u8], at: usize) -> Option<u32> {
    Some(u32::from(u16::from_le_bytes(
        b.get(at..at + 2)?.try_into().ok()?,
    )))
}

fn le24(b: &[u8], at: usize) -> Option<u32> {
    let s = b.get(at..at + 3)?;
    Some(u32::from(s[0]) | u32::from(s[1]) << 8 | u32::from(s[2]) << 16)
}

/// An image's media type, width and height as its first bytes name them
/// (PNG, JPEG, GIF, WebP); none: no image this program reads.
pub fn image_of(b: &[u8]) -> Option<(&'static str, u32, u32)> {
    if b.starts_with(b"\x89PNG\r\n\x1a\n") && b.get(12..16) == Some(b"IHDR") {
        let w = u32::from_be_bytes(b.get(16..20)?.try_into().ok()?);
        let h = u32::from_be_bytes(b.get(20..24)?.try_into().ok()?);
        return Some(("image/png", w, h));
    }
    if b.starts_with(b"GIF87a") || b.starts_with(b"GIF89a") {
        return Some(("image/gif", le16(b, 6)?, le16(b, 8)?));
    }
    if b.starts_with(b"RIFF") && b.get(8..12) == Some(b"WEBP") {
        return match b.get(12..16)? {
            b"VP8 " if b.get(23..26) == Some(&[0x9d, 0x01, 0x2a]) => {
                Some(("image/webp", le16(b, 26)? & 0x3fff, le16(b, 28)? & 0x3fff))
            }
            b"VP8L" if b.get(20) == Some(&0x2f) => {
                let bits = u32::from_le_bytes(b.get(21..25)?.try_into().ok()?);
                Some((
                    "image/webp",
                    (bits & 0x3fff) + 1,
                    ((bits >> 14) & 0x3fff) + 1,
                ))
            }
            b"VP8X" => Some(("image/webp", le24(b, 24)? + 1, le24(b, 27)? + 1)),
            _ => None,
        };
    }
    if b.starts_with(&[0xff, 0xd8]) {
        let mut at = 2;
        loop {
            if *b.get(at)? != 0xff {
                return None;
            }
            while *b.get(at)? == 0xff {
                at += 1;
            }
            let marker = *b.get(at)?;
            at += 1;
            if matches!(marker, 0x01 | 0xd0..=0xd7) {
                continue;
            }
            let len = be16(b, at)? as usize;
            if len < 2 {
                return None;
            }
            if matches!(marker, 0xc0..=0xc3 | 0xc5..=0xc7 | 0xc9..=0xcb | 0xcd..=0xcf) {
                return Some(("image/jpeg", be16(b, at + 5)?, be16(b, at + 3)?));
            }
            at += len;
        }
    }
    None
}

/// Why `bytes` is no text attachment: not UTF-8, or a control character
/// other than a line break, a carriage return or a tab.
fn text_refused(bytes: &[u8]) -> Option<&'static str> {
    match std::str::from_utf8(bytes) {
        Err(_) => Some("the text is no UTF-8"),
        Ok(t)
            if t.chars()
                .any(|c| c.is_control() && !matches!(c, '\n' | '\r' | '\t')) =>
        {
            Some("the text holds a control character")
        }
        Ok(_) => None,
    }
}

/// The display name of `name`: its last part (never a path), one line.
fn clean_name(name: &str, max_bytes: usize) -> Result<String, String> {
    let last = name.rsplit(['/', '\\']).next().unwrap_or_default().trim();
    if last.is_empty() || last.chars().any(char::is_control) {
        return Err("the name is empty or holds a control character".into());
    }
    Ok(cut(last.to_string(), max_bytes))
}

/// The attachment `attachment_id` at its newest version; none: no such one.
pub fn get(sources: &Path, attachment_id: &str) -> Result<Option<Attachment>, String> {
    match safe_id(attachment_id) {
        true => latest(sources, &[ATTACHMENTS, attachment_id, VERSIONS]),
        false => Ok(None),
    }
}

/// Every attachment on file at its newest version.
pub fn all(sources: &Path) -> Result<Vec<Attachment>, String> {
    let Some((dir, _)) = store::existing(sources, &[ATTACHMENTS])? else {
        return Ok(Vec::new());
    };
    let mut out = Vec::new();
    for id in store::children(&dir)? {
        if let Some(a) = get(sources, &id)? {
            out.push(a);
        }
    }
    Ok(out)
}

/// The attachments of `session_id`, the oldest first.
pub fn of_session(sources: &Path, session_id: &str) -> Result<Vec<Attachment>, String> {
    let mut out: Vec<Attachment> = all(sources)?
        .into_iter()
        .filter(|a| a.session_id == session_id)
        .collect();
    out.sort_by(|a, b| {
        (a.created_unix_ms, &a.attachment_id).cmp(&(b.created_unix_ms, &b.attachment_id))
    });
    Ok(out)
}

/// The bytes of a kept attachment; none: not kept (removed, lapsed or
/// never there).
pub fn bytes(sources: &Path, attachment_id: &str) -> Result<Option<Vec<u8>>, String> {
    if !safe_id(attachment_id) {
        return Ok(None);
    }
    match store::existing(sources, &[ATTACHMENTS, attachment_id])? {
        None => Ok(None),
        Some((dir, owner)) => store::read(&dir, owner, BYTES),
    }
}

fn drop_bytes(sources: &Path, attachment_id: &str) -> Result<(), String> {
    if let Some((dir, _)) = store::existing(sources, &[ATTACHMENTS, attachment_id])? {
        match std::fs::remove_file(dir.join(BYTES)) {
            Err(e) if e.kind() != std::io::ErrorKind::NotFound => {
                return Err(format!("{}: {e}", dir.join(BYTES).display()));
            }
            _ => {}
        }
    }
    Ok(())
}

/// The owners' own step of `a` (a send or a lapse): its next version, no
/// request; false: another writer was first.
fn stepped(sources: &Path, a: &Attachment, next: Attachment) -> Result<bool, String> {
    let (dir, _) = store::ensure(sources, &[ATTACHMENTS, &a.attachment_id, VERSIONS])?;
    let next = next.stamped(a.version + 1, "", [0; 32]);
    store::publish(&dir, &store::name(a.version + 1), &next.encode()?)
}

/// Every pending attachment older than `BSC_AI_ATTACHMENT_PENDING_MS` at
/// `now_unix_ms` lapses (its bytes deleted); how many did.
pub fn expire(sources: &Path, cfg: &AiConfig, now_unix_ms: u64) -> Result<usize, String> {
    let mut n = 0;
    for a in all(sources)? {
        if a.expires_unix_ms(cfg).is_some_and(|at| at <= now_unix_ms) {
            let next = Attachment {
                state: State::Expired,
                changed_unix_ms: now_unix_ms,
                ..a.clone()
            };
            if stepped(sources, &a, next)? {
                drop_bytes(sources, &a.attachment_id)?;
                n += 1;
            }
        }
    }
    Ok(n)
}

/// `bsc.ai.attachment.add`: `bytes` as a new pending attachment of
/// `session_id` named `name` of `media_type`. The receipt's resource is
/// its id. Refused with the reason: no such session, an archived one, a
/// name out of form, a media type not admitted or not its bytes', an
/// image too large or a text not UTF-8 or with a control character, a
/// size above the bound, the session's images or the store at their
/// bounds.
#[allow(clippy::too_many_arguments)]
pub fn add(
    sources: &Path,
    cfg: &AiConfig,
    session_id: &str,
    name: &str,
    media_type: &str,
    bytes: &[u8],
    request_id: &str,
    now_unix_ms: u64,
) -> Result<Receipt, String> {
    if !safe_id(session_id) {
        return Err(format!("{session_id} is no session id"));
    }
    let attachment_id = new_id('a', request_id);
    let sha256 = darkbot_bsc_record::sha256(bytes);
    let request = Request {
        request_id,
        action: ACTION_ADD,
        resource: &attachment_id,
        expected_version: 0,
        words: vec![
            session_id.to_string(),
            name.to_string(),
            media_type.to_string(),
            darkbot_bsc_record::hex(&sha256),
        ],
        now_unix_ms,
    };
    expire(sources, cfg, now_unix_ms)?;
    let c = &cfg.attachments;
    let receipt = change::<Attachment>(
        sources,
        &[ATTACHMENTS, &attachment_id, VERSIONS],
        &request,
        &mut |_| {
            match sessions::session(sources, session_id)? {
                None => return Err(format!("{session_id} is no session")),
                Some(s) if s.archived => return Err(format!("{session_id} is archived")),
                Some(_) => {}
            }
            let name = clean_name(name, cfg.limits.title_max_bytes)?;
            if !c.media_types.iter().any(|t| t == media_type) {
                return Err(format!(
                    "{media_type} is no media type admitted ({})",
                    c.media_types.join(", ")
                ));
            }
            if bytes.is_empty() || bytes.len() as u64 > c.max_bytes {
                return Err(format!(
                    "{} bytes: an attachment holds 1 to {} bytes",
                    bytes.len(),
                    c.max_bytes
                ));
            }
            let (kind, width_px, height_px) = if ATTACHMENT_IMAGE_TYPES.contains(&media_type) {
                let (found, w, h) = image_of(bytes)
                    .ok_or_else(|| format!("the bytes are no image of {media_type}"))?;
                if found != media_type {
                    return Err(format!("the bytes are {found}, not {media_type}"));
                }
                if w == 0 || h == 0 || w.max(h) > c.image_max_edge_px {
                    return Err(format!(
                        "the image is {w}x{h} px; its longest edge is at most {} px",
                        c.image_max_edge_px
                    ));
                }
                (Kind::Image, Some(w), Some(h))
            } else {
                if let Some(why) = text_refused(bytes) {
                    return Err(why.into());
                }
                (Kind::Text, None, None)
            };
            let kept: Vec<Attachment> = all(sources)?
                .into_iter()
                .filter(|a| a.state.kept())
                .collect();
            let images = kept
                .iter()
                .filter(|a| a.session_id == session_id && a.kind == Kind::Image)
                .count();
            if kind == Kind::Image && images >= c.images_per_session_max {
                return Err(format!(
                    "the session holds {images} images (BSC_AI_IMAGES_PER_SESSION_MAX={})",
                    c.images_per_session_max
                ));
            }
            let stored: u64 = kept.iter().map(|a| a.size_bytes).sum();
            if stored + bytes.len() as u64 > c.store_max_bytes {
                return Err(format!(
                    "the store holds {stored} bytes; with this one above BSC_AI_ATTACHMENT_STORE_MAX_BYTES={}",
                    c.store_max_bytes
                ));
            }
            // The bytes first: a version names only bytes on file.
            let (dir, _) = store::ensure(sources, &[ATTACHMENTS, &attachment_id])?;
            match crate::sources::write_new(&dir.join(BYTES), bytes) {
                Ok(()) => {}
                Err(e) if e.kind() == std::io::ErrorKind::AlreadyExists => {
                    let on_file = store::read(
                        &dir,
                        crate::sources::private_directory(&dir).map_err(|r| r.to_string())?,
                        BYTES,
                    )?;
                    if on_file.map(|b| darkbot_bsc_record::sha256(&b)) != Some(sha256) {
                        return Err(format!("{attachment_id} holds other bytes"));
                    }
                }
                Err(e) => return Err(format!("{}: {e}", dir.join(BYTES).display())),
            }
            Ok(Attachment {
                attachment_id: attachment_id.clone(),
                version: 0,
                session_id: session_id.to_string(),
                name,
                media_type: media_type.to_string(),
                kind,
                size_bytes: bytes.len() as u64,
                sha256,
                width_px,
                height_px,
                state: State::Pending,
                created_unix_ms: now_unix_ms,
                changed_unix_ms: now_unix_ms,
                transcript_seq: None,
                upload_request_id: request_id.to_string(),
                request_id: String::new(),
                request_sha256: [0; 32],
            })
        },
    )?;
    Ok(receipt)
}

/// `bsc.ai.attachment.remove`: the operator removes a pending attachment
/// (its bytes deleted). Refused with the reason: no such attachment, one
/// not pending.
pub fn remove(
    sources: &Path,
    cfg: &AiConfig,
    attachment_id: &str,
    request_id: &str,
    now_unix_ms: u64,
) -> Result<Receipt, String> {
    if !safe_id(attachment_id) {
        return Err(format!("{attachment_id} is no attachment id"));
    }
    expire(sources, cfg, now_unix_ms)?;
    let current = get(sources, attachment_id)?.map_or(0, |a| a.version);
    let request = Request {
        request_id,
        action: ACTION_REMOVE,
        resource: attachment_id,
        expected_version: current,
        words: Vec::new(),
        now_unix_ms,
    };
    let receipt = change::<Attachment>(
        sources,
        &[ATTACHMENTS, attachment_id, VERSIONS],
        &request,
        &mut |now| match now {
            None => Err(format!("{attachment_id} is no attachment")),
            Some(a) if a.state != State::Pending => Err(format!(
                "{attachment_id} is {}, not PENDING",
                a.state.name()
            )),
            Some(a) => Ok(Attachment {
                state: State::Removed,
                changed_unix_ms: now_unix_ms,
                ..a.clone()
            }),
        },
    )?;
    if receipt.applied() {
        drop_bytes(sources, attachment_id)?;
    }
    Ok(receipt)
}

/// Why `ids` cannot be sent with a prompt of `session_id` now: more than
/// a prompt takes, named twice, not the session's, not pending.
pub fn sendable(
    sources: &Path,
    cfg: &AiConfig,
    session_id: &str,
    ids: &[String],
    now_unix_ms: u64,
) -> Result<Option<String>, String> {
    if ids.len() > cfg.attachments.per_prompt_max {
        return Ok(Some(format!(
            "{} attachments; a prompt takes at most {}",
            ids.len(),
            cfg.attachments.per_prompt_max
        )));
    }
    for (n, id) in ids.iter().enumerate() {
        if ids[..n].contains(id) {
            return Ok(Some(format!("{id} is named twice")));
        }
        match get(sources, id)? {
            Some(a) if a.session_id != session_id => {
                return Ok(Some(format!("{id} is another session's")));
            }
            Some(a) if a.state != State::Pending => {
                return Ok(Some(format!("{id} is {}, not PENDING", a.state.name())));
            }
            Some(a) if a.expires_unix_ms(cfg).is_some_and(|at| at <= now_unix_ms) => {
                return Ok(Some(format!("{id} has lapsed")));
            }
            Some(_) => {}
            None => return Ok(Some(format!("{id} is no attachment"))),
        }
    }
    Ok(None)
}

/// The attachments `ids` sent with the prompt at `seq` of `session_id`
/// (each SENT, bound to it); one already bound to it stays.
pub fn bind(
    sources: &Path,
    session_id: &str,
    ids: &[String],
    seq: u64,
    now_unix_ms: u64,
) -> Result<(), String> {
    for id in ids {
        loop {
            let a = get(sources, id)?.ok_or_else(|| format!("{id} is gone"))?;
            if a.session_id != session_id {
                return Err(format!("{id} is another session's"));
            }
            if a.state == State::Sent && a.transcript_seq == Some(seq) {
                break;
            }
            if a.state != State::Pending {
                return Err(format!("{id} is {}, not PENDING", a.state.name()));
            }
            let next = Attachment {
                state: State::Sent,
                changed_unix_ms: now_unix_ms,
                transcript_seq: Some(seq),
                ..a.clone()
            };
            if stepped(sources, &a, next)? {
                break;
            }
        }
    }
    Ok(())
}

#[cfg(test)]
pub(crate) mod tests {
    use super::super::config::tests::CONFIG;
    use super::super::tests::sources;
    use super::super::{APPLIED, REJECTED_INVALID};
    use super::*;

    /// A PNG of `w` by `h` px (its signature and header; enough for the
    /// owner's check).
    pub(crate) fn png(w: u32, h: u32) -> Vec<u8> {
        let mut b = b"\x89PNG\r\n\x1a\n\0\0\0\x0dIHDR".to_vec();
        b.extend_from_slice(&w.to_be_bytes());
        b.extend_from_slice(&h.to_be_bytes());
        b.extend_from_slice(&[8, 6, 0, 0, 0, 0, 0, 0, 0]);
        b
    }

    /// AI-K12: the first bytes of PNG, GIF, JPEG and the three WebP forms
    /// name their type and size; other bytes none.
    #[test]
    fn an_images_type_and_size_come_from_its_first_bytes() {
        assert_eq!(image_of(&png(640, 480)), Some(("image/png", 640, 480)));
        assert_eq!(
            image_of(b"GIF89a\x20\x03\x58\x02"),
            Some(("image/gif", 800, 600))
        );
        let jpeg = [
            0xff, 0xd8, 0xff, 0xe0, 0x00, 0x04, 0x4a, 0x46, 0xff, 0xc0, 0x00, 0x11, 0x08, 0x01,
            0xe0, 0x02, 0x80, 0x03,
        ];
        assert_eq!(image_of(&jpeg), Some(("image/jpeg", 640, 480)));
        let mut vp8x = b"RIFF\0\0\0\0WEBPVP8X\x0a\0\0\0\0\0\0\0".to_vec();
        vp8x.extend_from_slice(&[0x7f, 0x02, 0x00, 0xdf, 0x01, 0x00]);
        assert_eq!(image_of(&vp8x), Some(("image/webp", 640, 480)));
        let mut vp8 = b"RIFF\0\0\0\0WEBPVP8 \0\0\0\0\0\0\0\x9d\x01\x2a".to_vec();
        vp8.extend_from_slice(&[0x80, 0x02, 0xe0, 0x01]);
        assert_eq!(image_of(&vp8), Some(("image/webp", 640, 480)));
        let bits: u32 = (640 - 1) | ((480 - 1) << 14);
        let mut vp8l = b"RIFF\0\0\0\0WEBPVP8L\0\0\0\0\x2f".to_vec();
        vp8l.extend_from_slice(&bits.to_le_bytes());
        assert_eq!(image_of(&vp8l), Some(("image/webp", 640, 480)));
        assert_eq!(image_of(b"hello"), None);
        assert_eq!(image_of(&[0xff, 0xd8, 0x00]), None);
    }

    /// AI-K12: an upload is checked and kept pending with its bytes (the
    /// same request again: its receipt); refused with the reason: another
    /// type than its bytes, too large, an image's edge, a text with a
    /// control character, no session; removed (bytes gone), sent with a
    /// prompt only while pending and the session's, bound once; a pending
    /// one lapses after its period.
    #[test]
    fn an_attachment_is_checked_kept_sent_removed_and_lapses() {
        let src = sources("attachments");
        let mut cfg = AiConfig::parse(CONFIG).unwrap();
        cfg.attachments.images_per_session_max = 2;
        let sid = sessions::session_create(&src, &cfg, "", "A", "c1", 1)
            .unwrap()
            .resource;
        let other = sessions::session_create(&src, &cfg, "", "B", "c2", 1)
            .unwrap()
            .resource;
        let add = |name: &str, t: &str, b: &[u8], r: &str, now: u64| {
            add(&src, &cfg, &sid, name, t, b, r, now).unwrap()
        };
        let img = add("../shots/a.png", "image/png", &png(800, 600), "u1", 10);
        assert_eq!((img.outcome, img.version), (APPLIED, 1), "{:?}", img.reason);
        assert_eq!(
            add("../shots/a.png", "image/png", &png(800, 600), "u1", 11).line(),
            img.line()
        );
        let a = get(&src, &img.resource).unwrap().unwrap();
        assert_eq!(
            (
                a.name.as_str(),
                a.kind,
                a.state,
                a.width_px,
                a.height_px,
                a.size_bytes
            ),
            (
                "a.png",
                Kind::Image,
                State::Pending,
                Some(800),
                Some(600),
                png(800, 600).len() as u64
            )
        );
        assert_eq!(bytes(&src, &img.resource).unwrap(), Some(png(800, 600)));
        assert_eq!(
            a.expires_unix_ms(&cfg),
            Some(10 + cfg.attachments.pending_ms)
        );
        let refused = |r: Receipt| {
            assert_eq!(r.outcome, REJECTED_INVALID, "{r:?}");
            r.reason.unwrap()
        };
        assert!(
            refused(add("x.png", "image/jpeg", &png(8, 8), "u2", 12)).contains("not image/jpeg")
        );
        assert!(
            refused(add("x.png", "image/png", &png(9000, 8), "u3", 12)).contains("longest edge")
        );
        assert!(refused(add("x.txt", "text/plain", b"a\x07b", "u4", 12)).contains("control"));
        assert!(
            refused(add("x.bin", "application/zip", b"PK", "u5", 12)).contains("no media type")
        );
        let big = vec![b'a'; cfg.attachments.max_bytes as usize + 1];
        assert!(refused(add("x.txt", "text/plain", &big, "u6", 12)).contains("bytes"));
        assert!(
            super::add(&src, &cfg, "s-none", "x.txt", "text/plain", b"x", "u7", 12)
                .unwrap()
                .reason
                .unwrap()
                .contains("no session")
        );
        let txt = add(
            "log.txt",
            "text/plain",
            b"line one\n\tline two\r\n",
            "u8",
            13,
        );
        assert_eq!(txt.outcome, APPLIED);
        let img2 = add("b.png", "image/png", &png(10, 10), "u9", 14);
        assert!(refused(add("c.png", "image/png", &png(10, 10), "u10", 15)).contains("images"));
        // Removed: its bytes gone, not pending any more.
        let r = remove(&src, &cfg, &img2.resource, "r1", 16).unwrap();
        assert_eq!(r.outcome, APPLIED, "{r:?}");
        assert_eq!(bytes(&src, &img2.resource).unwrap(), None);
        assert!(refused(remove(&src, &cfg, &img2.resource, "r2", 16).unwrap()).contains("REMOVED"));
        // Sent: only the session's pending ones, each once.
        let ids = vec![img.resource.clone(), txt.resource.clone()];
        assert_eq!(sendable(&src, &cfg, &sid, &ids, 17).unwrap(), None);
        assert!(
            sendable(&src, &cfg, &other, &ids, 17)
                .unwrap()
                .unwrap()
                .contains("another session")
        );
        let twice = vec![img.resource.clone(), img.resource.clone()];
        assert!(
            sendable(&src, &cfg, &sid, &twice, 17)
                .unwrap()
                .unwrap()
                .contains("twice")
        );
        assert!(
            sendable(&src, &cfg, &sid, std::slice::from_ref(&img2.resource), 17)
                .unwrap()
                .unwrap()
                .contains("REMOVED")
        );
        bind(&src, &sid, &ids, 5, 18).unwrap();
        bind(&src, &sid, &ids, 5, 19).unwrap();
        let sent = get(&src, &img.resource).unwrap().unwrap();
        assert_eq!(
            (sent.state, sent.transcript_seq, sent.version),
            (State::Sent, Some(5), 2)
        );
        assert!(
            sendable(&src, &cfg, &sid, &ids, 20)
                .unwrap()
                .unwrap()
                .contains("SENT")
        );
        assert!(refused(remove(&src, &cfg, &img.resource, "r3", 20).unwrap()).contains("SENT"));
        // A pending one lapses after its period; its bytes go.
        let late = add("late.txt", "text/plain", b"x", "u11", 100);
        assert_eq!(
            expire(&src, &cfg, 100 + cfg.attachments.pending_ms - 1).unwrap(),
            0
        );
        assert_eq!(
            expire(&src, &cfg, 100 + cfg.attachments.pending_ms).unwrap(),
            1
        );
        assert_eq!(
            get(&src, &late.resource).unwrap().unwrap().state,
            State::Expired
        );
        assert_eq!(bytes(&src, &late.resource).unwrap(), None);
        assert_eq!(of_session(&src, &sid).unwrap().len(), 4);
        let _ = std::fs::remove_dir_all(&src);
    }
    /// AI-K12: a prompt with the session's pending attachments binds them
    /// to its item in one step (the same request again: its receipt, still
    /// bound); one that cannot be sent refuses the prompt and binds none.
    #[test]
    fn a_prompt_sends_its_pending_attachments() {
        let src = sources("attachments-prompt");
        let cfg = AiConfig::parse(CONFIG).unwrap();
        let sid = sessions::session_create(&src, &cfg, "", "A", "c1", 1)
            .unwrap()
            .resource;
        let a = super::add(&src, &cfg, &sid, "a.png", "image/png", &png(4, 4), "u1", 2)
            .unwrap()
            .resource;
        let t = super::add(&src, &cfg, &sid, "t.md", "text/markdown", b"# x", "u2", 2)
            .unwrap()
            .resource;
        let gone = super::add(&src, &cfg, &sid, "g.txt", "text/plain", b"g", "u3", 2)
            .unwrap()
            .resource;
        assert!(remove(&src, &cfg, &gone, "r1", 3).unwrap().applied());
        let refused =
            sessions::prompt_with(&src, &cfg, &sid, "look", &[a.clone(), gone], "p1", 4).unwrap();
        assert_eq!(refused.outcome, REJECTED_INVALID);
        assert!(refused.reason.unwrap().starts_with("the attachments: "));
        assert_eq!(get(&src, &a).unwrap().unwrap().state, State::Pending);
        let ids = vec![a.clone(), t.clone()];
        let r = sessions::prompt_with(&src, &cfg, &sid, "look", &ids, "p2", 5).unwrap();
        assert_eq!((r.outcome, r.version), (APPLIED, 1), "{r:?}");
        assert_eq!(
            sessions::prompt_with(&src, &cfg, &sid, "look", &ids, "p2", 6)
                .unwrap()
                .line(),
            r.line()
        );
        let item = sessions::last_item(&src, &sid).unwrap().unwrap();
        assert_eq!(item.attachments, ids);
        for id in &ids {
            let x = get(&src, id).unwrap().unwrap();
            assert_eq!((x.state, x.transcript_seq), (State::Sent, Some(1)));
        }
        let plain = sessions::prompt(&src, &cfg, &sid, "again", "p3", 7).unwrap();
        assert!(plain.applied());
        assert!(
            sessions::last_item(&src, &sid)
                .unwrap()
                .unwrap()
                .attachments
                .is_empty()
        );
        let _ = std::fs::remove_dir_all(&src);
    }
}
