# Design principles

- `usage-over-silence`: Print command usage over a silent `--help`, serving `help-exits-zero`. `node src/index.js --help`
- `start-must-run`: Keep the start script passing over a broken entry, serving `start-exits-zero`. `npm start`

The help path costs a noisier success. The start path does not prove help.
These extra lines make the file longer than the old 32-line cap.
A principle may explain its cost or limit without failing a line count.
The checks stay the commands this repo already has.
Line 10
Line 11
Line 12
Line 13
Line 14
Line 15
Line 16
Line 17
Line 18
Line 19
Line 20
Line 21
Line 22
Line 23
Line 24
Line 25
Line 26
Line 27
Line 28
Line 29
Line 30
Line 31
Line 32
Line 33
