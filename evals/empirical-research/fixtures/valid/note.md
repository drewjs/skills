# Research

## Question
Should this CLI keep printing usage on `--help`?

## Evidence
- `node src/index.js --help`: exit 0, printed usage: harbor-cli

## Affects
- `help-exits-zero`: helps because `--help` exits 0
- `usage-over-silence`: helps because usage is printed

## Recommendation
adopt

## Confidence
high

## Next probe
none
