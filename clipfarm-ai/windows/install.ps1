# Installs everything ClipFarm needs inside this folder. Safe to run again: finished steps are skipped.
param([switch]$LanguageModel, [switch]$NoLanguageModel)
$ErrorActionPreference = 'Stop'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$Root = Split-Path $PSScriptRoot
. (Join-Path $PSScriptRoot 'lib.ps1')
$Tools = Join-Path $Root 'tools'; $Models = Join-Path $Root 'models'; $Cache = Join-Path $Root 'tools\downloads'
$HF = 'https://huggingface.co'

function Find-Python {
    foreach ($v in '3.12', '3.13', '3.11', '3.14') {
        if (Get-Command py.exe -ErrorAction SilentlyContinue) {
            $p = & cmd /c "py -$v -c ""import sys,struct;print(sys.executable if struct.calcsize('P')==8 else '')"" 2>nul"
            if ($LASTEXITCODE -eq 0 -and $p) { return "$p".Trim() }
        }
        $d = Join-Path $env:LOCALAPPDATA ("Programs\Python\Python" + $v.Replace('.', '') + "\python.exe")
        if (Test-Path $d) { return $d }
    }
}

function Install-WithWinget($id, $name, $page) {
    if (-not (Get-Command winget.exe -ErrorAction SilentlyContinue)) { throw "$name is needed. Install it from $page and run Install.bat again." }
    if ((Read-Host "$name is needed. Install it now with winget? [Y/n]") -match '^[nN]') { throw "$name is needed. Install it from $page and run Install.bat again." }
    & winget.exe install --exact --id $id --source winget --accept-package-agreements --accept-source-agreements
}

try {
    Say "`nClipFarm AI setup" Green
    Say "Everything goes into $Root`n"
    $free = (Get-PSDrive -Name ($Root.Substring(0, 1))).Free / 1GB
    if ($free -lt 8) { throw ("Only {0:N1} GB is free on this drive. Setup needs about 8 GB, and recordings need far more." -f $free) }

    Say '1/6 Python'
    $venv = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path $venv)) {
        $py = Find-Python
        if (-not $py) { Install-WithWinget 'Python.Python.3.12' 'Python 3.12' 'https://www.python.org/downloads/'; $py = Find-Python }
        if (-not $py) { throw 'Python was installed but not found yet. Close this window and run Install.bat again.' }
        & $py -m venv (Join-Path $Root '.venv')
        if ($LASTEXITCODE) { throw 'The Python environment could not be created.' }
    }
    & $venv -m pip install --disable-pip-version-check -q --only-binary=:all: -r (Join-Path $Root 'backend\requirements.txt')
    if ($LASTEXITCODE) { throw 'The Python packages could not be installed. The lines above say why.' }

    Say '2/6 Microsoft Visual C++ runtime'
    $vc = Get-ItemProperty 'HKLM:\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\X64' -ErrorAction SilentlyContinue
    if (-not $vc -or $vc.Installed -ne 1) { Install-WithWinget 'Microsoft.VCRedist.2015+.x64' 'The Microsoft Visual C++ runtime' 'https://aka.ms/vs/17/release/vc_redist.x64.exe' }

    Say '3/6 FFmpeg (about 200 MB)'
    if (-not (Test-Path (Join-Path $Tools 'ffmpeg'))) {
        $ff = 'https://github.com/BtbN/FFmpeg-Builds/releases/download/latest'; $n = 'ffmpeg-master-latest-win64-gpl.zip'
        $zip = Join-Path $Cache $n
        Get-Download "$ff/$n" $zip (Get-RemoteHash "$ff/checksums.sha256" $n) 'FFmpeg'
        Expand-Tool $zip (Join-Path $Tools 'ffmpeg') 'ffprobe.exe'
        Remove-Item -LiteralPath $zip
    }

    Say '4/6 Speech recognition for AMD, Intel and NVIDIA graphics (Vulkan, 21 MB)'
    if (-not (Test-Path (Join-Path $Tools 'whisper'))) {
        $zip = Join-Path $Cache 'whisper-vulkan.zip'
        Get-Download 'https://github.com/lemonade-sdk/whisper.cpp-rocm/releases/download/v1.8.4/whisper-v1.8.4-windows-vulkan-x64.zip' $zip 'e0d20a0f92e31b98adc0faf71172efc810b701e6391a9d858ca045bff26f77cd' 'whisper.cpp'
        Expand-Tool $zip (Join-Path $Tools 'whisper') 'whisper-server.exe'
        Remove-Item -LiteralPath $zip
    }

    Say '5/6 Hebrew speech model by ivrit.ai (1.6 GB) sound tagger (6 MB) and voice model (30 MB)'
    Get-Download "$HF/ivrit-ai/whisper-large-v3-turbo-ggml/resolve/main/ggml-model.bin" (Join-Path $Models 'ggml-ivrit-large-v3-turbo.bin') 'c8090411113357097bfafc2b8e228ec1639fa7f5fe4ecb5d054ac0ccef8641b1' 'Hebrew speech model'
    $tag = "$HF/k2-fsa/sherpa-onnx-ced-tiny-audio-tagging-2024-04-19/resolve/main"; $td = Join-Path $Models 'sound-tagger'
    Get-Download "$tag/model.int8.onnx" (Join-Path $td 'model.int8.onnx') '73aa22e783115f6a4ae169b36089907e07d0fd44795595eddea9c1bfc74cc945' 'Sound tagger'
    Get-Download "$tag/class_labels_indices.csv" (Join-Path $td 'class_labels_indices.csv') 'cdd1049833c4b86127c2773ac0d14a2754b6a6d0d1798002ed5c66e699708429' 'Sound names'

    Get-Download 'https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx' (Join-Path $Models 'speaker\3dspeaker_speech_campplus_sv_en_voxceleb_16k.onnx') '98daf9bcf1c8abf3db374fec4c27a5eda7c58705bb3f180d057b085a72a88bb5' 'Voice model'

    Say '6/6 Optional local language model'
    $gguf = Join-Path $Models 'Qwen3-4B-Q4_K_M.gguf'
    $want = $LanguageModel -or (Test-Path $gguf)
    if (-not $want -and -not $NoLanguageModel) {
        Say '  It reads the conversation around each moment and adjusts the humor score. ClipFarm works without it,'
        Say '  and if you already use Ollama or LM Studio you can connect that in Settings.'
        $want = (Read-Host '  Download it now (2.5 GB)? [y/N]') -match '^[yY]'
    }
    if ($want) {
        if (-not (Test-Path (Join-Path $Tools 'llama'))) {
            $zip = Join-Path $Cache 'llama-vulkan.zip'
            Get-Download 'https://github.com/ggml-org/llama.cpp/releases/download/b13876/llama-b13876-bin-win-vulkan-x64.zip' $zip '227f3851200b9dd7a9e9e1be385020ffbcb04a3307a6787c0f1ff24924fa4a86' 'llama.cpp'
            Expand-Tool $zip (Join-Path $Tools 'llama') 'llama-server.exe'
            Remove-Item -LiteralPath $zip
        }
        Get-Download "$HF/Qwen/Qwen3-4B-GGUF/resolve/main/Qwen3-4B-Q4_K_M.gguf" $gguf '7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5' 'Qwen3 4B'
        Say '  Turn it on in ClipFarm under Settings, Local language model.'
    }

    Say "`nChecking the installation`n"
    $env:PYTHONPATH = Join-Path $Root 'backend'
    & $venv -X utf8 -m clipfarm doctor
    if ($LASTEXITCODE) { throw 'Something is still missing. See the list above.' }
    try {
        $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'ClipFarm AI.lnk'
        $k = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
        $k.TargetPath = Join-Path $Root 'Start ClipFarm.bat'; $k.WorkingDirectory = $Root
        $k.IconLocation = Join-Path $PSScriptRoot 'clipfarm.ico'; $k.Description = 'Find the best moments in a stream'
        $k.Save()
        Say "`nA ClipFarm AI shortcut is on the desktop."
    }
    catch { Say "`nThe desktop shortcut could not be made ($($_.Exception.Message)). Start ClipFarm.bat works without it." Yellow }
    Say "`nDone. Open ""Start ClipFarm.bat"" to begin." Green
}
catch {
    Say "`nSetup stopped: $($_.Exception.Message)" Red
    exit 1
}
