# 启动 D/E 控制台（演示模式）
# 用法：powershell -ExecutionPolicy Bypass -File tools\start_console.ps1
$here = Split-Path -Parent $PSScriptRoot
$env:PYTHONPATH = $here
$env:DE_C2_MODE = "mock"
$env:DE_G1_MODE = "mock"
$py = "D:\XXY\AI大模型\TOB多智能体\代码相关\semantica-cn\.venv\Scripts\python.exe"
Set-Location $here
& $py run.py
