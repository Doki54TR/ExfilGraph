# Havuz üreticisini, bilgisayar uykuya geçmeden çalıştırır. Kalıcı güç ayarı DEĞİŞTİRMEZ.
# Kullanım (PowerShell, proje klasöründen):
#   powershell -ExecutionPolicy Bypass -File sim\baslat.ps1 configs/havuz.json -Paralel 3
# Koşu boyunca ekran açık kalır (parlaklığı kısabilirsiniz).
# Ctrl+C ile durdurulabilir; aynı komut kaldığı yerden devam eder. Dizüstü kapağını kapatmayın.
param(
    [Parameter(Mandatory = $true)][string]$Liste,
    [int]$Paralel = 1,
    [int]$EnCok = 0
)
$ErrorActionPreference = 'Stop'
Add-Type -Namespace Eg -Name Guc -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
$surekli = [uint32]2147483648  # ES_CONTINUOUS
$sistem = [uint32]3            # ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED: ekran kapanırsa Windows beklemeye geçiyor
if ([Eg.Guc]::SetThreadExecutionState($surekli -bor $sistem) -eq 0) { throw 'Uyku engellenemedi' }
try {
    $kok = Split-Path -Parent $PSScriptRoot
    $ev = (wsl.exe -d Ubuntu -- printenv HOME).Trim()
    $arg = @('-u', 'sim/havuz_uret.py', $Liste, '--paralel', $Paralel)
    if ($EnCok -gt 0) { $arg += @('--en-cok', $EnCok) }
    wsl.exe -d Ubuntu -u root --cd $kok -- "$ev/exfilgraph/.venv/bin/python" @arg
    $kod = $LASTEXITCODE
}
finally { [void][Eg.Guc]::SetThreadExecutionState($surekli) }
exit $kod
