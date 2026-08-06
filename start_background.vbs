Set WshShell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")

' 获取当前脚本所在的目录
currentDir = fso.GetParentFolderName(WScript.ScriptFullName)

' 设置工作目录为脚本所在目录，确保能找到 exe 文件
WshShell.CurrentDirectory = currentDir

' 启动 server，0 表示隐藏窗口
WshShell.Run "start_server.exe", 0

' 等待 1 秒，确保 server 先启动
WScript.Sleep 1000

' 启动 client，0 表示隐藏窗口
WshShell.Run "start_client.exe", 0
