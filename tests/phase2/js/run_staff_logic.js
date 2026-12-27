// Runs one part of web/staff_logic.js: node run_staff_logic.js <name> '<json list of arguments>'
const path = require("path");
const logic = require(path.join(__dirname, "..", "..", "..", "web", "staff_logic.js"));
const [name, rawArgs] = process.argv.slice(2);
if (!(name in logic)) {
  console.error(`staff_logic.js has no ${name}`);
  process.exit(2);
}
const part = logic[name];
const result = typeof part === "function" ? part(...JSON.parse(rawArgs || "[]")) : part;
process.stdout.write(JSON.stringify(result));
