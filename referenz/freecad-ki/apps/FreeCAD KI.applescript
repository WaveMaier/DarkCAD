-- FreeCAD KI: trägt FreeCAD bei den KI-Apps ein (nur falls nötig) und startet FreeCAD mit Bridge.
on run
	set binDir to POSIX path of (path to home folder) & ".local/bin/"
	set pathEnv to "PATH=/usr/bin:/bin:/usr/sbin:/sbin "
	try
		set connectOut to do shell script pathEnv & quoted form of (binDir & "fc-connect") & " all --dialog --brief 2>&1; true"
	on error errText
		set connectOut to errText
	end try
	try
		set startOut to do shell script pathEnv & quoted form of (binDir & "fc-mcp") & " --start-freecad 2>/dev/null; true"
	on error errText
		set startOut to errText
	end try
	if connectOut is "" then
		display dialog startOut with title "FreeCAD KI" buttons {"OK"} default button "OK" with icon note giving up after 4
	else
		display dialog connectOut & return & return & startOut with title "FreeCAD KI" buttons {"OK"} default button "OK" with icon note
	end if
	try
		tell application "FreeCAD" to activate
	end try
end run
