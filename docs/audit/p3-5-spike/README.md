# P3-5 spike S1 to S5

The five checks of design §5.9 that later P3-5 tasks build on. Results: `docs/phase3-log.md`, "P3-5: renderer install",
"Spike". Both Windows scripts (`S2Swap.java`, `s5_forced_fill.py`) list `%LOCALAPPDATA%\Sunroom\renderer` and `cache` (paths,
sizes, modification times) before and after, print `UNCHANGED` or `CHANGED` and exit 1 on a change. Run everything from the repo root in WSL, on the PC with the RTX 3070 Ti, SH3D 7.6.1 and the renderer
installed. `javac` below is `~/.local/opt/jdk-11.0.33+10/bin/javac`. SH3D's Windows runtime has `javaw.exe` only (no
`java.exe`), which has no console, so both Java programs take a report file.

    A=$(cmd.exe /c 'echo %TEMP%' 2>/dev/null); T="$(wslpath -u "${A%$'\r'}")"; D="$T/sunroom-p3-5-spike"
    W="/mnt/c/Program Files/Sweet Home 3D/runtime/bin/javaw.exe"

## S1: reaching GitHub (`GithubReach.java`)

    javac --release 8 -d "$D/s1" docs/audit/p3-5-spike/GithubReach.java
    (cd "$D/s1" && "$W" -cp "$(wslpath -w .)" GithubReach report.txt; cat report.txt)
    ~/.local/opt/SweetHome3D-7.5/runtime/bin/java -cp "$D/s1" GithubReach

## S2: the swap on Windows (`S2Swap.java`)

It deletes files from the folder it is given, so give it a copy, never the installed renderer. It points the
copy's kernel cache at a folder beside the copy.

    A=$(cmd.exe /c 'echo %LOCALAPPDATA%' 2>/dev/null); L="$(wslpath -u "${A%$'\r'}")"
    mkdir -p "$D/s2"; cp -r "$L/Sunroom/renderer" "$D/renderer"
    javac --release 8 -d "$D/s2" docs/audit/p3-5-spike/S2Swap.java
    (cd "$D/s2" && "$W" -cp "$(wslpath -w .)" S2Swap "$(wslpath -w "$D/renderer")" report.txt; echo "exit $?"; cat report.txt)
    rm -rf "$D"

## S3: `nvidia-smi`

    q='--query-gpu=name,driver_version,memory.total --format=csv,noheader,nounits'
    /mnt/c/Windows/System32/nvidia-smi.exe $q      # -> plugin/src/test/resources/sh3dgpu/sidecar/smi-windows.txt
    (cd /mnt/c && cmd.exe /c 'where nvidia-smi')
    command -v nvidia-smi; nvidia-smi $q           # WSL -> .../smi-wsl.txt
    ls /proc/driver/nvidia/version

## S4: SH3D's Linux launcher

SourceForge has no 7.6.1 Linux bundle (the 7.6.1 folder holds the Windows and macOS files only); sweethome3d.com offers
7.5 for Linux, so that is the bundle checked. The SHA-1 and SHA-256 SourceForge publishes are in the `net.sf.files`
JSON of the folder's page.

    f=SweetHome3D-7.5-linux-x64.tgz
    curl -fL -o ~/.cache/sunroom-render/$f https://sourceforge.net/projects/sweethome3d/files/SweetHome3D/SweetHome3D-7.5/$f/download
    sha1sum ~/.cache/sunroom-render/$f; sha256sum ~/.cache/sunroom-render/$f
    tar xzf ~/.cache/sunroom-render/$f -C ~/.local/opt
    cat ~/.local/opt/SweetHome3D-7.5/SweetHome3D; ~/.local/opt/SweetHome3D-7.5/runtime/bin/java -version

The environment a child process gets: a Java class that runs `env` with `ProcessBuilder(...).inheritIO()`, started as
`env -i PATH=/usr/bin:/bin HOME=$HOME <bundle>/runtime/bin/java -cp <classes> <class>`.

## S5: the forced fill (`s5_forced_fill.py`)

About 5 minutes of GPU time; check `nvidia-smi` first and run nothing else meanwhile.

    render-core/.venv/bin/python docs/audit/p3-5-spike/s5_forced_fill.py
