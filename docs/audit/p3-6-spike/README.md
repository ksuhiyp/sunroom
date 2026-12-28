# P3-6 spike S1 to S3

The checks of design §5.10, run on 28 Dec 2026 before the history's email rewrite (Task 2). Throwaway. Results in short:
`docs/phase3-log.md`, "P3-6: release", "Spike". Run everything from the repo root in WSL. `$S` below is any new, empty
folder outside the repo; delete it afterwards.

## S1 and S2: the plugin's `Download` against a real GitHub release asset (`RealFetch.java`)

The asset is the Linux python-build-standalone archive that `render-core/tools/build_zips.py`
`PYTHONS["linux-x86_64"]` pins (35,356,674 bytes, SHA-256
`f829adc9d888e76c8801b4799ed444188d35239fcae3a9808a99ec5cb0d8d92c`, both equal to the copy in `~/.cache/sunroom-render`).
Nothing is installed or unpacked, and no Sunroom folder or kernel cache is touched.

    (cd plugin && JAVA_HOME=$HOME/.local/opt/jdk-21.0.13+9 ./gradlew classes)
    ~/.local/opt/jdk-11.0.33+10/bin/javac --release 8 -cp plugin/build/classes/java/main -d $S/classes docs/audit/p3-6-spike/RealFetch.java
    URL='https://github.com/astral-sh/python-build-standalone/releases/download/20261021/cpython-3.13.17%2B20261021-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz'
    SIZE=35356674 SHA=f829adc9d888e76c8801b4799ed444188d35239fcae3a9808a99ec5cb0d8d92c

    # S1, Windows: SH3D's runtime has javaw.exe only (no java.exe), so the figures go to a report file
    A=$(cd /mnt/c && cmd.exe /c 'echo %TEMP%' 2>/dev/null); D="$(wslpath -u "${A%$'\r'}")/sunroom-p36-spike"
    mkdir -p "$D/classes" "$D/dl"; cp -r plugin/build/classes/java/main/. $S/classes/. "$D/classes/"
    (cd "$D" && "/mnt/c/Program Files/Sweet Home 3D/runtime/bin/javaw.exe" -cp "$(wslpath -w "$D/classes")" \
      sh3dgpu.install.RealFetch "$URL" $SIZE $SHA "$(wslpath -w "$D/dl")" "$(wslpath -w "$D/report.txt")"; cat report.txt)
    rm -rf "$D"

    # S2, Linux: the SH3D 7.5 bundle's Java
    mkdir -p $S/dl
    ~/.local/opt/SweetHome3D-7.5/runtime/bin/java -Djava.awt.headless=true -cp "plugin/build/classes/java/main:$S/classes" \
      sh3dgpu.install.RealFetch "$URL" $SIZE $SHA $S/dl $S/report.txt

| | Java | Verified | Bytes | Seconds |
| --- | --- | --- | --- | --- |
| S1, Windows | 11.0.18 (Azul), SH3D 7.6.1's `javaw.exe` | yes | 35,356,674 | 11.20 |
| S2, Linux (WSL), headless | 1.8.0_202 (Oracle), SH3D 7.5's bundle | yes | 35,356,674 | 13.39 |

No exception in either. The redirect chain (`curl -sIL`): `github.com` 302, then
`release-assets.githubusercontent.com` 200, with a signed query.

## S3: the rewrite's dry run

`git-filter-repo` 2.47.0 (the current PyPI release; `--version` prints `a40bce548d2c`), through `uvx`, with no
install. The mailmap has one line, `<ksuhiyp@gmail.com> <the old work address>`, which replaces the email and keeps the
name; it lives only in `$S`.

    git clone --no-local . $S/rewrite-dry && cd $S/rewrite-dry
    git log --all --format='%ae%n%ce' | sort -u | grep -vx ksuhiyp@gmail.com | sed 's/.*/<ksuhiyp@gmail.com> <&>/' > $S/mailmap
    git rev-list --all --count; git log --all --topo-order --reverse --format=%T > $S/trees.old
    git log --all --format='%an|%cn' | sort | uniq -c > $S/names.old
    python3 -I - > $S/msgs.old.json <<'PY'
    import subprocess, json
    out = subprocess.run(['git', 'log', '--all', '--format=%H%x00%T%x00%B%x00%x01'], capture_output=True, check=True).stdout
    d = {}
    for r in out.split(b'\x00\x01'):
        r = r.lstrip(b'\n')
        if r:
            h, t, b = r.split(b'\x00', 2)
            d[h.decode()] = (t.decode(), b.decode('utf-8', 'surrogateescape'))
    print(json.dumps(d))
    PY
    uvx git-filter-repo==2.47.0 --force --mailmap $S/mailmap
    git rev-list --all --count; git log --all --topo-order --reverse --format=%T | cmp - $S/trees.old
    git log --all --format='%ae%n%ce' | sort -u
    git log --all --format='%an|%cn' | sort | uniq -c | cmp - $S/names.old
    wc -l .git/filter-repo/commit-map; git for-each-ref refs/replace | wc -l

The messages are compared commit by commit through the commit map (`python3 -I msgs.py $S` in the clone):

    import subprocess,json,re,sys
    S=sys.argv[1]
    old=json.load(open(S+'/msgs.old.json'))
    m=dict(l.split() for l in open('.git/filter-repo/commit-map').read().split('\n')[1:] if l)
    def msg(h):
        return subprocess.run(['git','log','-1','--format=%T%x00%B',h],capture_output=True,check=True).stdout.decode('utf-8','surrogateescape').split('\x00',1)
    print('map entries',len(m),'old commits',len(old),'keys equal',set(m)==set(old),'distinct new',len(set(m.values())),'unchanged ids',sum(a==b for a,b in m.items()))
    H=re.compile(r'\b[0-9a-f]{7,40}\b')
    n=c=0; bad=[]; lines=[]; badtree=0
    for o,(t,b) in old.items():
        nt,nb=msg(m[o]); nb=nb.rstrip('\n'); ob=b.rstrip('\n')
        badtree+=nt!=t
        if ob==nb: continue
        c+=1
        a=ob.split('\n'); z=nb.split('\n')
        if len(a)!=len(z): bad.append((o,'line count')); continue
        for x,y in zip(a,z):
            if x==y: continue
            xs,ys=H.findall(x),H.findall(y)
            ok=H.sub('#',x)==H.sub('#',y) and len(xs)==len(ys)
            for p,q in zip(xs,ys):
                if p!=q:
                    full=[k for k in m if k.startswith(p)]
                    ok=ok and len(p)==len(q) and len(full)==1 and m[full[0]].startswith(q)
            lines.append((o[:7],m[o][:7],x,y))
            if not ok: bad.append((o,'not only hashes'))
    print('trees differing per map',badtree)
    print('messages changed',c,'lines changed',len(lines),'not explained',len(bad),bad[:5])
    for l in lines: print(f'{l[0]} -> {l[1]}\n  - {l[2]}\n  + {l[3]}')

### Results

| Check | Result |
| --- | --- |
| 1. Same number of commits | yes: 865 before, 865 after (`--all`) |
| 2. Same `%T` trees in the same order | yes: all 865 identical; also equal pair by pair through the commit map |
| 3. Only `ksuhiyp@gmail.com` left | yes: the one other address was on 656 commits as author or committer; names unchanged |
| 4. Changed message lines differ only in commit hashes | yes: 23 lines in 23 commits, listed below; no old hash is left in any message |
| 5. The commit map has one line per commit | yes: 865 entries under one header line (866 lines); every id changed |

- **Replace refs:** none in the clone (`git for-each-ref refs/replace` is empty). In 2.47.0 the default
  `--replace-refs` for a run like this is `delete-no-add`: replace refs that were there are deleted and none is added,
  so old commit ids do not resolve in the rewritten repo. (The `--help` text says `update-no-add`, which applies only to
  `--partial`, `--refs` and unmanaged output; `old-default` asks for the pre-2.45 `update-and-add`.) The commit map is
  the only record.
- **Refs:** filter-repo removed the clone's `origin` remote. The clone's `origin/*` branches became local branches: `main`
  and `chore/flatten-repo`, both rewritten. No tags.
- **`.git/filter-repo/suboptimal-issues`** lists only dates and one number (`20261120` ..., `1073741819`): no
  commit hash.
- **The old work address and its domain** are in no commit message and no file of any commit's changes (`git grep`
  at HEAD and `git log -S`: 0).
- **Tracked files still cite old hashes:** 440 mentions (273 distinct ids) in 47 files at HEAD, such as the roadmap's
  `done[].commit` and the logs. Trees are identical, so the rewrite does not touch them.

### The changed message lines

| Old commit | New commit | Old line | New line |
| --- | --- | --- | --- |
| `205c81d` | `70d39b7` | Roadmap: P3-5 merged as 5eebfde | Roadmap: P3-5 merged as 52c4288 |
| `c51b9a1` | `b1c386a` | Roadmap: P3-4 merged as aab68f1 | Roadmap: P3-4 merged as 8a374e3 |
| `b7c2ad0` | `ceb4a1a` | Roadmap: P3-3 merged as 2b53d1d | Roadmap: P3-3 merged as 86d6dd1 |
| `419a1ef` | `2e99183` | Roadmap: P3-2 merged as 1992e18 | Roadmap: P3-2 merged as d087238 |
| `75b9758` | `8e50dc0` | P3-2 (roadmap plan) moves to done with its branch's last commit af3a29e; | P3-2 (roadmap plan) moves to done with its branch's last commit ebffbf0; |
| `c54e790` | `8fdae10` | Review of 7a2e5b2: when the renderer ignores bye, close() kills it, and the | Review of b3e4861: when the renderer ignores bye, close() kills it, and the |
| `c80fe16` | `d24b557` | Roadmap: P3-1 merged as f17bc3d | Roadmap: P3-1 merged as 22ba5c6 |
| `26a167a` | `2ba1ff6` | P3-1 (roadmap plan) moves to done with its branch's last commit 68f26d3; | P3-1 (roadmap plan) moves to done with its branch's last commit 7730858; |
| `d38d3f0` | `a5f4f4b` | Roadmap: P2-10 merged as 056df31 | Roadmap: P2-10 merged as ca23e6a |
| `4716af1` | `51325ff` | and merged 14 Dec 2026, commit 54d3633, the records commit before this one). | and merged 14 Dec 2026, commit d579809, the records commit before this one). |
| `b649ab9` | `1c9c6ae` | Roadmap: P2-9 merged as 3dedc43 | Roadmap: P2-9 merged as 7a970b9 |
| `6579a63` | `6e80c36` | acf61d9 (BL-157) made the subject check leave pixels seen through glass out | 49389ff (BL-157) made the subject check leave pixels seen through glass out |
| `5632e11` | `1b5406d` | Plan: Phase 2 Plan 9 part 1, the eye verdict page (spec 56e9dd4) | Plan: Phase 2 Plan 9 part 1, the eye verdict page (spec 45c7202) |
| `af53797` | `ef24e31` | Roadmap: P2-8 merged as 0762164 | Roadmap: P2-8 merged as 43677f2 |
| `7609700` | `329a886` | Roadmap: P2-7 merged as f27e944 | Roadmap: P2-7 merged as d5e639c |
| `aa9dba4` | `679159b` | 17 tasks from docs/superpowers/specs/2026-11-28-phase2-plan7-lenses-design.md (5be8b91): a GPU spike first | 17 tasks from docs/superpowers/specs/2026-11-28-phase2-plan7-lenses-design.md (9883bb8): a GPU spike first |
| `1994263` | `f2d178b` | Roadmap: P2-RB merged as d5057ac | Roadmap: P2-RB merged as 6dbe618 |
| `ee0a661` | `e3fec01` | Fourteen tasks, subagent-driven on branch phase2-plan6-lamps-lit. Checked against main at e3e6398: every file, | Fourteen tasks, subagent-driven on branch phase2-plan6-lamps-lit. Checked against main at 95f81b1: every file, |
| `b3353db` | `0966ec3` | the stale GPU before caption fixed in eb06742, the rulings made while executing, the minors the | the stale GPU before caption fixed in 9e3e8c3, the rulings made while executing, the minors the |
| `8385b7f` | `149e23b` | Fixes the review findings on 40945b0: | Fixes the review findings on c62225c: |
| `d51ce35` | `99a3033` | Suhayb's final pick (spec section 12 as amended in b937407). The glowing triangles of a lamp's | Suhayb's final pick (spec section 12 as amended in f9e2a38). The glowing triangles of a lamp's |
| `fd9d1f8` | `ad88b6c` | phase1-log.md cites the final ./gradlew build windowsTest at 474ae90 | phase1-log.md cites the final ./gradlew build windowsTest at e4d589e |
| `8e225ec` | `297c29f` | The verification run of m2_check.py on 2dc3e08 (exit 0 in 166 s; Review | The verification run of m2_check.py on 7aeb4b2 (exit 0 in 166 s; Review |
