// Runs one function of copilot/phase1/web/logic.js: node run_logic.js <name> '<json list of arguments>'
// It prints the result as JSON. Used by tests/test_web_logic.py.
const path = require("path");
const logic = require(path.join(__dirname, "..", "..", "copilot", "phase1", "web", "logic.js"));
const [name, rawArgs] = process.argv.slice(2);
if (typeof logic[name] !== "function") {
  console.error(`logic.js has no function ${name}`);
  process.exit(2);
}
const args = JSON.parse(rawArgs || "[]");
process.stdout.write(JSON.stringify(logic[name](...args)));
