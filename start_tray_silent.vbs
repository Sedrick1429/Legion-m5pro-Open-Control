Set fso = CreateObject("Scripting.FileSystemObject")
dir = fso.GetParentFolderName(WScript.ScriptFullName)
Set sh = CreateObject("WScript.Shell")
sh.CurrentDirectory = dir
cmd = "pythonw.exe """ & dir & "\server.py"" --host 127.0.0.1 --port 18750 --tray --no-browser --replace"
sh.Run cmd, 0, False
