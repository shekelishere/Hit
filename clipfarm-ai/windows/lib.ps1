# Helpers for install.ps1. ASCII only: Windows PowerShell 5.1 reads scripts without a BOM in the system code page.
$Curl = (Get-Command curl.exe, curl -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1).Source

function Say($text, $color = 'Gray') { Write-Host $text -ForegroundColor $color }

function Test-Hash($path, $sha) { (Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash -eq $sha }

function Get-Download {
    # Resumes a partial file, and accepts the result only when its SHA-256 matches.
    param([string]$Url, [string]$Dest, [string]$Sha, [string]$Label)
    if (Test-Path -LiteralPath $Dest) {
        if (Test-Hash $Dest $Sha) { Say "  $Label is already here."; return }
        Say "  $Label differs from the expected file and is downloaded again." Yellow
        Move-Item -LiteralPath $Dest "$Dest.old" -Force
    }
    New-Item -ItemType Directory -Force (Split-Path $Dest) | Out-Null
    Say "  Downloading $Label"
    $part = "$Dest.part"
    for ($i = 1; $i -le 2; $i++) {
        if ((Test-Path -LiteralPath $part) -and (Test-Hash $part $Sha)) { break }
        & $Curl -L --fail --retry 5 --retry-delay 3 --connect-timeout 30 -C - --progress-bar -o $part $Url
        $code = $LASTEXITCODE
        if ((Test-Path -LiteralPath $part) -and (Test-Hash $part $Sha)) { break }
        if ($code -ne 0 -and $code -ne 33 -and $code -ne 22) { throw "Downloading $Label stopped (curl code $code). Run Install.bat again and it continues where it stopped." }
        if (Test-Path -LiteralPath $part) { Remove-Item -LiteralPath $part }   # complete but wrong: start over once
        if ($i -eq 2) { throw "$Label could not be downloaded correctly from $Url" }
    }
    Move-Item -LiteralPath $part $Dest -Force
}

function Expand-Tool {
    # Unpacks into a fresh folder and swaps it in only when the needed program is inside.
    param([string]$Zip, [string]$Dest, [string]$Needs)
    $tmp = "$Dest.new"
    if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
    Expand-Archive -LiteralPath $Zip -DestinationPath $tmp -Force
    if (-not (Get-ChildItem -LiteralPath $tmp -Recurse -Filter $Needs | Select-Object -First 1)) { throw "$Needs was not found inside $Zip" }
    if (Test-Path -LiteralPath $Dest) { Remove-Item -LiteralPath $Dest -Recurse -Force }
    Move-Item -LiteralPath $tmp $Dest
}

function Get-RemoteHash($ListUrl, $Name) {
    $line = (& $Curl -sSL --fail --retry 3 $ListUrl) | Where-Object { $_ -match ('\s\*?' + [regex]::Escape($Name) + '$') } | Select-Object -First 1
    if (-not $line) { throw "The checksum list at $ListUrl does not mention $Name" }
    ($line -split '\s+')[0]
}
