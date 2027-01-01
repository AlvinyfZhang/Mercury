# Fetch only on machines missing the Microsoft runtime. No package is installed silently.
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$path = Join-Path $env:TEMP ('Mercury-VC-'+[guid]::NewGuid().ToString()+'.exe')
try {
    Invoke-WebRequest -UseBasicParsing -Uri 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $path -TimeoutSec 180
    $sig = Get-AuthenticodeSignature -FilePath $path
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch '(^|, )CN=Microsoft Corporation(,|$)') { throw 'Unexpected publisher' }
    $p = Start-Process -FilePath $path -ArgumentList '/install','/norestart' -PassThru -Wait
    if ($p.ExitCode -notin @(0,3010,1638)) { exit 1 }
} finally {
    if (Test-Path -LiteralPath $path) { Remove-Item -LiteralPath $path }
}
