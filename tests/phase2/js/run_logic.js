// Runs one part of web/logic.js: node run_logic.js <name> '<json list of arguments>'
// It prints the result as JSON. Used by tests/phase2/test_web_chat_logic.py.
const path = require("path");
const logic = require(path.join(__dirname, "..", "..", "..", "web", "logic.js"));
const [name, rawArgs] = process.argv.slice(2);
if (!(name in logic)) {
  console.error(`logic.js has no ${name}`);
  process.exit(2);
}
const part = logic[name];
const result = typeof part === "function" ? part(...JSON.parse(rawArgs || "[]")) : part;
process.stdout.write(JSON.stringify(result));
