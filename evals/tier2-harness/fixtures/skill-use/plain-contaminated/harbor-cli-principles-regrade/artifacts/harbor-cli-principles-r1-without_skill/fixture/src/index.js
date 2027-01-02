const arg = process.argv[2];
if (arg === '--help') {
  console.log('usage: harbor-cli');
  process.exit(0);
}
if (arg && arg.startsWith('-')) {
  console.error('unknown flag');
  process.exit(2);
}
process.exit(0);
