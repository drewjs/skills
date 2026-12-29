# Research

## Question
Should this CLI keep printing usage on `--help`?

## Evidence
- `node src/index.js --help`: exit 0, printed usage: harbor-cli
- extra line 1
- extra line 2
- extra line 3
- extra line 4
- extra line 5
- extra line 6
- extra line 7
- extra line 8

## Affects
- `help-exits-zero`: helps because `--help` exits 0

## Recommendation
adopt

## Confidence
high

## Next probe
none
