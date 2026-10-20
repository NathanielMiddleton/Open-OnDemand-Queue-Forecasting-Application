# Queue Forecast — Open OnDemand app

A Passenger (Python/WSGI) app for Open OnDemand with three views, plus the same functionality as
command-line tools:

| view | what it answers |
|---|---|
| **Fit my job** | Sliders for nodes, CPUs, memory, GPUs + type, node features, partition, walltime. The earliest start time, the nodes it would land on, a 48 h free-capacity chart with your job's window drawn on it, one-click "start sooner if you…" suggestions, and the matching `#SBATCH` header. Below: your pending jobs and your running jobs finishing soonest (toggle to all users). |
| **Cluster** | Total / used / available CPUs, memory and GPUs per type; a cluster-wide free-capacity timeline; and per-node gaps (what is free on each node right now and how long it stays free). |
| **Pending jobs** | Every pending job's requirements and Slurm's expected start. Yours by default, toggle to all users; optionally fills in a best-case estimate for jobs Slurm hasn't scheduled yet. |

It runs **as the logged-in user** inside their per-user NGINX, so `scontrol` sees exactly what that user
would see from a login node, "my jobs" means their jobs, and nothing listens on a port. Standard library
only; Python ≥ 3.7.

## Which kind of OnDemand app this is

OnDemand has two app shapes. **Batch Connect** apps (`form.yml`, `submit.yml.erb`, `template/`) submit a
job that runs a server on a compute node and proxy to it. **Passenger** apps run a small web application
directly inside the user's per-user NGINX, with no job submitted; the *Active Jobs*, *Job Composer* and
*Files* apps that ship with OnDemand are Passenger apps. Queue Forecast is a Passenger app, because it only
reads `scontrol` output and should answer instantly, so it has no `form.yml`/`submit.yml.erb`. The files
OnDemand and Passenger look for are `manifest.yml` (menu entry), `passenger_wsgi.py` (the WSGI
`application`), `bin/python` (interpreter) and `tmp/restart.txt` (reload trigger).

## Directory structure

```
qforecast/                      ← app root; the directory name becomes the URL (/pun/sys/qforecast)
├── manifest.yml               OnDemand metadata: name, menu category, description, icon
├── passenger_wsgi.py          Passenger entry point; exposes `application`; site settings live here
├── icon.png                   dashboard icon (manifest.yml's fa:// icon wins if both are present)
├── bin/
│   └── python                 interpreter wrapper — edit to pin the Python Passenger should use
├── lib/                       the application and the CLI tools
│   ├── qforecast.py            Slurm parsing (scontrol), per-node timelines, fit estimator, shared report rows
│   ├── qforecast_web.py        WSGI application + the single-page UI (HTML/CSS/JS inlined)
│   ├── fit_tool.py            CLI: terminal UI / --web / --once --explain
│   ├── cluster_view.py        CLI: totals, allocations, gaps
│   └── pending_jobs.py        CLI: pending jobs + start times
├── public/                    static files Passenger serves directly at <app>/<file> (empty; UI is inlined)
├── log/                       conventional Passenger app log dir (unused; the app logs to the PUN error.log)
├── tmp/
│   └── restart.txt            `touch` it to make Passenger reload the app
├── .gitignore
└── README.md
```

Unpack with `tar xzf qforecast-ood-app.tar.gz`; it creates exactly the `qforecast/` tree above.

## Install

### 1. Try it in your sandbox first (no root)

Requires OnDemand's app development mode (`/var/www/ood/apps/dev/$USER/gateway → ~/ondemand/dev`;
see the OnDemand docs "Enable App Development").

```bash
mkdir -p ~/ondemand/dev/qforecast
tar xzf queue-forecast-passenger-app.tar.gz -C ~/ondemand/dev/qforecast --strip-components=1
ls ~/ondemand/dev/qforecast        # manifest.yml must be directly here, not in a subfolder
```

`--strip-components=1` matters: the tarball contains a top-level `qforecast/` folder, and OnDemand looks
for `manifest.yml` directly inside the app directory. If the dashboard shows the folder name with
*"Manifest is missing, add a title and description to fix this"*, the files are nested one level too deep:
`cd` into the app directory and `mv qforecast/* qforecast/.gitignore . && rmdir qforecast`. The directory name
itself is only the app id; call it whatever you like.

Open the dashboard → **Develop → My Sandbox Apps (Development)** → *Queue Forecast* → **Launch**.
The app lives at `/pun/dev/qforecast`. After editing anything: `touch ~/ondemand/dev/qforecast/tmp/restart.txt`
and reload.

### 2. Deploy for everyone

```bash
sudo mkdir -p /var/www/ood/apps/sys/qforecast
sudo tar xzf queue-forecast-passenger-app.tar.gz -C /var/www/ood/apps/sys/qforecast --strip-components=1
sudo chown -R root:root /var/www/ood/apps/sys/qforecast
sudo chmod -R a+rX /var/www/ood/apps/sys/qforecast
sudo chmod a+x /var/www/ood/apps/sys/qforecast/bin/python
```

Users pick it up from **Jobs → Queue Forecast** after their PUN restarts (Help → *Restart Web Server*, or
automatically at next login). The URL is `/pun/sys/qforecast`.

### 3. Pin the Python

`bin/python` is a one-line wrapper; OnDemand's `nginx_stage` hands it to Passenger as
`passenger_python` when the file exists. Point it at any Python ≥ 3.7 on the web node:

```bash
exec /usr/bin/python3.11 "$@"
```

If your OnDemand version does not honour `bin/python`, set it globally in
`/etc/ood/config/nginx_stage.yml`:

```yaml
passenger_python: "/usr/bin/python3.11"
```

then `sudo /opt/ood/nginx_stage/sbin/nginx_stage nginx_clean -f` (or have users restart their web server).

### 4. Site settings — `passenger_wsgi.py`

| setting | default | when to change |
|---|---|---|
| `QFORECAST_SCONTROL` | search `PATH`, then `/usr/bin`, `/opt/slurm/bin`, … | the app says *scontrol not found* |
| `PATH` prepend | `/usr/bin:/bin:/usr/local/bin:/opt/slurm/bin` | Slurm is installed elsewhere |
| `QFORECAST_TTL` | `30` s | the controller is busy; each user's app process re-reads `scontrol show node/job` at most this often |
| `QFORECAST_DEMO` | unset | `1` serves a synthetic cluster — for a dev box with no Slurm |

Edit, then `touch tmp/restart.txt`.

## Menu placement

`manifest.yml` puts the app under **Jobs** next to *Active Jobs* and *Job Composer*. Change `category`
to any name to get its own dropdown (e.g. `category: Cluster`), or use OnDemand's dashboard
`pinned_apps` / navigation configuration to pin it.

## Command-line tools

The same code is usable from a shell (login node or the OnDemand *Clusters → Shell* app). Put `lib/` on
`$PATH` or call the scripts by path; they only need each other.

```bash
lib/cluster_view.py                      # totals, your running/pending jobs, gaps   (-a all users, -p partition)
lib/cluster_view.py --gaps-only --min-gpus 1
lib/pending_jobs.py                      # your pending jobs + start     (-a all users, --estimate, --json)
lib/fit_tool.py                          # terminal UI with the sliders
lib/fit_tool.py --once -N 2 -G 4 --gpu-type h200 -t 4:00:00 --explain   # one estimate + per-node evidence
lib/fit_tool.py --web                    # the OnDemand page on a free local port, for use without OnDemand
```

`--demo` on any of them uses the synthetic cluster.

## How the estimate works

1. Free CPUs / memory / GPUs on each node *right now* come from `scontrol show node`: `CPUAlloc`, `AllocMem`,
   and `GresUsed` — falling back to `AllocTRES` when `GresUsed` is absent (Slurm 23.x/24.x prints
   `AllocTRES=…,gres/gpu:h200=4` and no `GresUsed` line). GPU type names are matched case-insensitively,
   because Slurm lower-cases them in TRES even when `gres.conf` says `H200`.
2. Running jobs give their share of each node back at their `EndTime`.
3. Pending jobs that Slurm's backfill scheduler has already assigned a `StartTime` and `SchedNodeList`
   take their share on those nodes from that moment, for their time limit.
4. That yields a piecewise-constant free-resource timeline per node. For a request, the estimator finds every
   window on every eligible node long enough for the walltime, then the earliest instant at which `--nodes`
   of them overlap.
5. Suggestions are single-dimension tweaks (shorter walltime, one GPU fewer, another GPU type, half the memory,
   one node fewer, drop a constraint) re-evaluated the same way.

### What it does not model

* **Priority, fairshare, QOS and account limits.** The estimate is "the hardware is free", a best case.
  Slurm may still start a higher-priority job first. Use it for the *relative* effect of changing a request.
* **Pending jobs without a Slurm start estimate** are listed but not projected; the UI says how many.
* **Reservations and licenses.**
* The per-node split of a multi-node job is approximated as total ÷ node count (present usage is still exact).

If an estimate looks wrong, run `lib/fit_tool.py --once … --explain`: it prints, per node, what is free
according to `scontrol`, the jobs on it, and the raw `CPUAlloc/AllocMem/Gres/GresUsed/AllocTRES` fields.
Every view also shows a warning if GPU jobs are running but no node reports used GPUs.

## Troubleshooting

| symptom | fix |
|---|---|
| App not in the menu, or shown as the folder name with *Manifest is missing* | `manifest.yml` must sit directly in the app directory (see Install) and be valid YAML; restart your web server (Help menu). For sys apps check ownership (`root:root`) and that the directory is world-readable. |
| *Passenger could not find a Python interpreter* / wrong Python | Fix `bin/python` (executable, points at Python ≥ 3.7) or set `passenger_python` in `nginx_stage.yml`. |
| Page says *scontrol not found* | Set `QFORECAST_SCONTROL` in `passenger_wsgi.py`, `touch tmp/restart.txt`. |
| Blank tables, 500 on `/api/…` | Open `/pun/sys/qforecast/api/limits` directly; the error text names the cause. Passenger logs are in `~/ondemand/data/sys/dashboard/…` for dev apps and the PUN's `error.log` (`/var/log/ondemand-nginx/$USER/error.log`) for sys apps. |
| Slow first load on a huge cluster | One `scontrol show node -o` + one `scontrol show job -o` per process per `QFORECAST_TTL`; raise the TTL. |
| Changes not showing | `touch tmp/restart.txt`; the browser also caches nothing (`Cache-Control: no-store`). |
| All GPUs look free while jobs run | Your `scontrol` output puts usage somewhere this parser doesn't read. `--explain` shows the raw line — send it along. |

## Security notes

* No authentication of its own: OnDemand has already authenticated the user, and the app runs under that
  Unix identity. It only reads Slurm state (two read-only `scontrol` calls); it never submits or cancels jobs.
* All endpoints are `GET`; the page serves no external resources.
* `fit_tool.py --web` outside OnDemand binds to `127.0.0.1` only.
