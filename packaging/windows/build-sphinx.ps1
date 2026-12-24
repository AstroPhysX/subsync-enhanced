# Build the legacy CMU libraries using the upstream Visual Studio projects.
$ErrorActionPreference = 'Stop'
function Invoke-Checked([string]$Command, [string[]]$Arguments) {
    & $Command @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) { throw "$Command failed ($LASTEXITCODE)" }
}

function Get-Source([string]$Name, [string]$Url, [string]$Hash) {
    $archive = Join-Path $env:RUNNER_TEMP "$Name.tar.gz"
    $root = Join-Path $env:RUNNER_TEMP "subsync-sphinx-source/$Name"
    New-Item -ItemType Directory -Force $root | Out-Null
    Invoke-Checked 'curl.exe' @('--fail', '--location', '--retry', '3', '--output', $archive, $Url)
    if ((Get-FileHash $archive -Algorithm SHA256).Hash -ne $Hash) {
        throw "SHA-256 mismatch: $Name"
    }
    Invoke-Checked 'tar.exe' @('-xzf', $archive, '-C', $root, '--strip-components=1')
    if (!(Test-Path (Join-Path $root "$Name.sln"))) { throw "Missing $Name.sln" }
    return $root
}

function Build-Library([string]$Root, [string]$Name, [string]$Destination) {
    # Use the solution so the old $(SolutionDir) references still work. Only
    # build the library target, not the optional demos or Python bindings.
    Invoke-Checked 'MSBuild.exe' @((Join-Path $Root "$Name.sln"), "/t:$Name", '/m',
        '/p:Configuration=Release', '/p:Platform=x64', '/p:PlatformToolset=v143',
        '/p:WindowsTargetPlatformVersion=10.0', '/verbosity:minimal')
    New-Item -ItemType Directory -Force "$Destination/bin", "$Destination/lib", "$Destination/licenses" | Out-Null
    Copy-Item -Recurse (Join-Path $Root 'include') $Destination
    foreach ($extension in @('dll', 'lib')) {
        $expected = Join-Path $Root "bin/Release/x64/$Name.$extension"
        if (!(Test-Path $expected)) {
            $matches = @(Get-ChildItem $Root -Recurse -File -Filter "$Name.$extension")
            if ($matches.Count -ne 1) { throw "Cannot uniquely locate $Name.$extension in $Root" }
            $expected = $matches[0].FullName
        }
        $folder = if ($extension -eq 'dll') { 'bin' } else { 'lib' }
        Copy-Item $expected (Join-Path $Destination "$folder/$Name.$extension")
    }
    Copy-Item (Join-Path $Root 'LICENSE') "$Destination/licenses/$Name-LICENSE.txt"
}

# These exact archives and checksums have already been used successfully in
# the local Flatpak. Keep their source trees adjacent as required by upstream.
$sphinx = Get-Source 'sphinxbase' 'https://deb.debian.org/debian/pool/main/s/sphinxbase/sphinxbase_0.8+5prealpha+1.orig.tar.gz' 'f72bdb59e50b558bed47cc2105777200d2b246a0f328e913de16a9b22f9a246f'
$pocket = Get-Source 'pocketsphinx' 'https://archive.ubuntu.com/ubuntu/pool/universe/p/pocketsphinx/pocketsphinx_0.8.0+real5prealpha+1.orig.tar.gz' 'ef5bb5547e2712bdf571f256490ef42a47962033892efd9d7df8eed7fe573ed9'
Build-Library $sphinx 'sphinxbase' $env:SPHINXBASE_DIR
Build-Library $pocket 'pocketsphinx' $env:POCKETSPHINX_DIR
