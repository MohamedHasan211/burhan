# برهان · Burhan

Judges his numbers with mathematics, and shows the arithmetic behind every number
on the screen.

Burhan does not know what a good number is. It knows what his own records can and
cannot distinguish, and it says which of the two it is doing. There is no score, no
rating, no threshold that was picked for him. Every figure is a link: click it and
you get the formula, his numbers substituted into it, the intermediate steps, and
the source of every input.

## Install

The primary path is `install.py`, because it is the part that is tested:

```powershell
python install.py
```

Run it from an extracted copy of the repository. It copies the tool to
`%USERPROFILE%\burhan`, writes the `burhan` command, and runs the installed copy's
own self-test. If that self-test fails it says so and exits non-zero; it never
reports a success it did not see.

The shortcut, once the repository is on GitHub:

```powershell
irm https://raw.githubusercontent.com/MohamedHasan211/burhan/main/install.ps1 | iex
```

`install.ps1` only downloads the archive, extracts it, and calls `install.py`. It
has not been run on a Windows machine in this build. If it fails, these three lines
do the same thing by hand:

```powershell
git clone https://github.com/MohamedHasan211/burhan
cd burhan
python install.py
```

If PowerShell refuses to run the script, add
`-ExecutionPolicy Bypass -File install.ps1` to the command, or use the three lines
above. If Python is missing, install it from python.org and run the command again;
`install.ps1` opens that page for you and stops rather than pretending to succeed.

## The window

Double-click **Burhan.cmd** in the tool's folder, or the Burhan icon on the desktop.
A page opens with two sides: on the left a form where you type one day's numbers and
a list of the records you already have; on the right the judgments for the metric you
pick, and every number in them is clickable. Click a number and the panel on the right
shows its formula, your numbers substituted into it, the steps, and where every input
came from.

There are no commands in it. The buttons are Report, Settings, Update and Quit. The
report button builds the same single HTML file the command line builds and opens it in
a second tab.

The window runs a small server on your own machine, on 127.0.0.1, with a token that is
made fresh every time it starts, so nothing else on the machine or the network can drive
it. It closes itself after an hour with no use.

From a terminal, the same thing: `burhan ui`, or option 16 in run.bat.

## Updating

From the window: **Update**, then **Install it**. From the menu: option **15**. Either
way it downloads the new version, checks the hash of every file, runs the new version's
own self-test in a staging folder, and only then replaces the files, keeping the old
ones in `data/backup-<version>-<time>`. Your records are in `data/` and are never
touched by an update.

An update from 1.0.1 brings the window with it: `burhan_ui.py`, `burhan_ui.html` and
`Burhan.cmd` arrive in the same folder, so after updating, double-click `Burhan.cmd`.
Nothing needs reinstalling.

## The first three things to do

```
burhan add --date 2026-12-15 --platform tiktok --set reach=2200 --set likes=40 --set comments=6 --set saves=9
burhan judge --all
burhan report --open
```

`add` records one day. `judge` prints the verdicts with their arithmetic. `report`
writes one HTML file and opens it.

## Every command

```
add        record one day of numbers
list       show the records, newest last
series     which series exist, how long, over what span
show       one series with the source of every record, and its level
judge      every judgment a metric supports (--metric reach, or --all)
trend      is there a direction
point      is this value outside his own record (--value 3000)
compare    before and after a date (--cut 2026-12-08)
ratio      a rate, pooled, with its interval (--key engagement_rate)
report     one HTML file with the numbers, the verdicts and every calculation
import     records from a CSV or a JSON file
ingest     read every CSV in a folder, each file exactly once
watch      keep reading a folder as files arrive
export     write the whole data file somewhere
settings   the two conventions, alpha and power
demo       a labelled demo, kept apart from his record
doctor     what this machine has, and what the tool will do with it
selftest   check the tool itself, with values known outside this code
update     check for a newer version and install it
version    which version this is
```

`run.bat` is the same list as a numbered menu, and item 16 opens the window.

## The six things a judgment can say

| state | what it means |
|---|---|
| measured | a description of the data, no claim in it |
| decided | the test reaches the significance level printed on the card |
| inside the noise | the difference is inside what the data's own spread allows |
| impossible with this data | with this many records no test of this kind can reach that level, and the arithmetic that makes it impossible is on the card |
| limit of this data | what this much data could detect, so he knows what it cannot |
| forecast, not a promise | an interval for the next record, never a single number |

The fourth one is the point of the tool. With three records a trend test cannot
reach any sane level, and the card says so with the number `2/3! = 0.33` in it,
rather than reporting "no trend". Those are different statements and only one of
them is true.

## The mathematics, and why each part earned its place

- **Ratios** — engagement rate, save rate, share rate, reach per follower, booking
  rate, revenue per booking, cost per booking. A ratio is computed only when both
  of its parts are in the same record, and it is pooled across records rather than
  averaged, so a record with more reach carries the weight it deserves.
- **Statistics** — mean, median, sample standard deviation, median absolute
  deviation, quantiles, coefficient of variation, standard error, and a t interval
  for the mean. The median and the MAD are there because one wild post should not
  decide what "normal" is for the rest.
- **Probability** — the normal, Student's t, the binomial and the Poisson, each
  implemented here and each tested against a published table value or an exact
  count. Proportions get a Wilson interval and an exact Clopper-Pearson interval,
  and the report prints both so the approximation can be seen against the exact one.
- **Trend** — Mann-Kendall for "is there a direction" without assuming the trend is
  a straight line (with an exact permutation count up to seven records), Theil-Sen
  for a slope one wild record cannot drag, Sen's interval for that slope, least
  squares for the line and R², and compound growth for a rate that means something
  over time.
- **Power** — the smallest difference his data could detect, and how many records a
  change of a given size would need. This is the branch that keeps the tool honest:
  it turns "no difference found" into "a difference smaller than this would have
  been invisible", which is what the data actually says.

Every series is judged **per platform**, never pooled across platforms. Reach on
TikTok and reach on Facebook are two populations with two scales, and a slope
through the mixture is a trend of neither. So a metric with records from two
platforms produces two sets of judgments, each on its own records and its own
count, and one card that compares the platforms with each other. A platform with
four records gets the "impossible with this data" card instead of borrowing
strength from the other one. Pooling is right for a ratio and wrong for a series.

Every one of those has a test against a value that does not come from this code:
table values for the t distribution, `2/1024` for a binomial tail, `2/70` for
Fisher on a perfect table, `2/120` for the exact Mann-Kendall p on five rising
points, slope 0.6 and R² 0.6 for the textbook least-squares series.

## What it does not do

- It does not read his accounts. Nothing is fetched from a platform.
- It does not decide from a threshold. The only two numbers that are conventions
  are alpha and power, they are printed on every card that used them, and
  `burhan settings --alpha 0.01` changes them.
- It does not weight a save above a share, or a follower above a booking. A
  weighting would be a judgement, and a judgement is not a measurement.
- It does not forecast past one step, and the forecast is an interval.
- It does not call a number good or bad.

## Where the numbers come from

`data/burhan.json` holds the records. Every record carries its own source line:

- a number he typed is recorded as typed, with the time;
- a number from a CSV is recorded with the file name, the line in it, the time it
  was read, and the file's sha256;
- a file already read is refused the second time, by that hash, so importing the
  same export twice cannot double his history;
- a column he added himself, in his own words, becomes a metric under that name.

Nothing here is believed because it arrived. An imported number is a claim with a
date on it, and the report shows it beside the day it was read.

## Updating

```
burhan update --check     look
burhan update             install
```

The update downloads the manifest, downloads every file it names, checks each
file's sha256 against the manifest, runs the new version's own self-test in a
staging folder, and only then copies it over the installed one. The previous files
are kept in `data/backup-<version>-<time>`. If anything fails, nothing is replaced
and the reason is printed. The update path exists in the first version that is
installed, so it works from that version rather than from a later one.

## Self-test

```
burhan selftest
```

prints one line per check and a final count, for example `76 of 76 passed`. Every
check is a value known independently of this code. If the count is not complete,
the tool is not in the state it claims to be in.

## Working on the tool

The tool itself needs Python 3.8 or newer and nothing else: no third-party packages, no
Node, no browser. That is the whole runtime.

The two test layers are:

```
python burhan.py selftest           the checks, each against a value from outside this code
python -m unittest discover -s tests   the same plus end-to-end runs of every command
```

There is a third piece, `tests/browser.mjs`, which is not part of the suite and is not
needed to use the tool: it opens the window in a real browser, clicks every control,
checks what the page shows, and writes one screenshot per step. It needs its own
tools:

1. **Node 18 or newer** (`node --version`).
2. **Chrome, Chromium or Edge installed.** It is found automatically: `$BURHAN_BROWSER`,
   then `$PUPPETEER_EXECUTABLE_PATH`, then `$CHROME_PATH`, then the usual install
   folders for the system (Program Files and `%LOCALAPPDATA%` on Windows,
   `/Applications` on macOS, `/usr/bin` and `/opt` on Linux), then `PATH`. To point it
   at one directly: `BURHAN_BROWSER=/path/to/chrome node tests/browser.mjs ...`.
3. **puppeteer-core**, resolved the ordinary way from a `node_modules` folder in the
   tool's own folder:

```
npm install --no-save puppeteer-core
```

`--no-save` keeps it out of any package file, and `.gitignore` keeps `node_modules`,
the screenshots and the log out of the repository.

Run it in two terminals, from the tool's folder:

```
python burhan_ui.py --no-browser          # prints: Burhan is open at http://127.0.0.1:PORT/?k=TOKEN
node tests/browser.mjs "http://127.0.0.1:PORT/?k=TOKEN"
```

The URL is the one the server printed, token included; without the token the page
refuses to answer. The screenshots and `log.txt` go to a fresh folder under the
system's temporary directory unless you give a folder as the second argument, and the
script prints the folder it used when it finishes:

```
node tests/browser.mjs "http://127.0.0.1:PORT/?k=TOKEN" shots
```

It exits 0 when every step passed, 1 when a step failed (the line says which), and 2
when Node, the browser or puppeteer-core is missing.

## Files

- `burhan.py` — the commands
- `burhan_prob.py` — the distributions
- `burhan_stats.py` — statistics and the two-sample comparisons
- `burhan_trend.py` — trend, slope and forecast
- `burhan_ratio.py` — the ratios and their formulas
- `burhan_calc.py` — the number and its arithmetic, held together
- `burhan_judge.py` — the verdicts
- `burhan_report.py` — the HTML report, and the check that every number on it
  carries a calculation
- `burhan_store.py` — the records, their sources, and the CSV ingest
- `burhan_update.py` — the update path
- `burhan_doctor.py` — the environment
- `burhan_selftest.py` — the checks
- `burhan_ui.py`, `burhan_ui.html` — the window: a local server and one page
- `Burhan.cmd` — double-click to open the window
- `install.ps1`, `install.py`, `run.bat` — installation and the menu
- `tests/` — the same checks plus end-to-end runs of every command and of the
  update path
- `tests/browser.mjs` — the window driven with real clicks in a real browser, one
  screenshot per step; development evidence, needs Node and a browser of its own
