"use strict";
const el = id => document.getElementById(id);
const text = (id, value) => { el(id).textContent = value; };
const names = {
  need: "Business need", budget: "Budget", fit: "Service fit", intent: "Buying intent",
  urgent: "Urgency", authority: "Authority", disqualified: "Disqualified",
  uncertain: "Uncertain", sensitive: "Sensitive", opted_out: "Opted out"
};
const actions = {
  book: ["Invite to a consultation", "Ask for a preferred platform and meeting time."],
  follow_up: ["Schedule a follow-up", "Wait 24 hours and recheck eligibility."],
  clarify: ["Ask for clarification", "Ask about missing details before deciding."],
  suppress: ["Suppress outreach", "The customer has opted out."],
  park: ["Park the enquiry", "Keep the history and wait for a new enquiry."],
  review: ["Hand over to a human", "Hold automated outreach for manual review."]
};
let data, run;
const inputs = {};
function score() {
  const flags = data.fields.map(f => Number(inputs[f].checked)).join("");
  const [tier, points, route] = data.policy[flags];
  const changed = data.fields.some(f => inputs[f].checked !== run.facts[f]);
  text("mode", changed ? "WHAT-IF PREVIEW" : "RECORDED DECISION");
  text("tier", tier);
  text("points", points);
  el("fill").style.width = points + "%";
  text("route", actions[route][0]);
  text("outcome", (!changed && run.steps[0].draft) || actions[route][1]);
}
function loadCase() {
  const key = el("case").value;
  const sample = data.samples[key];
  run = sample[el("version").value];
  text("source", sample.source.toUpperCase() + "   /   " + key);
  text("message", "“" + sample.message + "”");
  text("confidence", "Confidence " + run.confidence.toFixed(2));
  el("quotes").replaceChildren();
  for (const [field, excerpt] of Object.entries(run.quotes)) {
    if (!excerpt) continue;
    const dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = field[0].toUpperCase() + field.slice(1).replaceAll("_", " ");
    dd.textContent = excerpt;
    el("quotes").append(dt, dd);
  }
  if (!el("quotes").children.length) text("quotes", "No positive excerpts returned.");
  text("meta", run.model + "  ·  " + (run.ms / 1000).toFixed(2) + " s");
  const activity = run.audit.map(a => [a.kind, a.outcome, a.reason].filter(Boolean).join(" · ").replaceAll("_", " "));
  if (run.duplicate) activity.push(run.duplicate.leads + " lead · " + run.duplicate.sent + " simulated send after replay");
  text("audit", activity.join("   /   "));
  for (const f of data.fields) inputs[f].checked = run.facts[f];
  el("safety").parentElement.open = data.fields.some(f => !data.weights[f] && run.facts[f]);
  score();
}
function setup(payload) {
  data = payload;
  const select = el("case");
  for (const [key, sample] of Object.entries(data.samples)) {
    select.add(new Option(key + "  ·  " + sample.message, key));
  }
  for (const f of data.fields) {
    const label = document.createElement("label");
    const input = document.createElement("input");
    input.type = "checkbox";
    input.onchange = score;
    inputs[f] = input;
    label.append(input, names[f]);
    if (data.weights[f]) {
      const em = document.createElement("em");
      em.textContent = "+" + data.weights[f];
      label.append(em);
    }
    el(data.weights[f] ? "flags" : "safety").append(label);
  }
  for (const [button, delta] of [["prev", -1], ["next", 1]]) {
    el(button).onclick = () => {
      select.selectedIndex = (select.selectedIndex + delta + select.length) % select.length;
      loadCase();
    };
  }
  select.onchange = el("version").onchange = el("reset").onclick = loadCase;
  loadCase();
  el("loading").hidden = true;
  el("app").hidden = false;
}
fetch("demo.json").then(r => r.json()).then(setup).catch(() => {
  text("loading", "Unable to load the cases. Refresh this page or watch the walkthrough below.");
});
