/* ============================================================== */
/* B2B Router Troubleshoot — UI logic                              */
/*                                                                    */
/* Flow:                                                              */
/*   1) User enters customer_id, hits Resolve  -> POST /api/resolve    */
/*   2) Info panel fills in (router IP, interface, customer name)     */
/*   3) User picks action (+ target) and hits Run                    */
/*      -> POST /api/troubleshoot                                     */
/*   4) Terminal panel streams colourised lines + summary pills       */
/* ============================================================== */
(function () {
  "use strict";

  // ----- DOM handles -----
  const $ = (id) => document.getElementById(id);
  const form        = $("resolve-form");
  const custInput   = $("customer-id");
  const resolveBtn  = $("resolve-btn");
  const runBtn      = $("run-btn");
  const diagnoseBtn = $("diagnose-btn");
  const targetInput = $("target");
  const infoEmpty   = $("info-empty");
  const infoCard    = $("info-card");
  const infoName    = $("info-name");
  const infoId      = $("info-id");
  const infoRouter  = $("info-router");
  const infoIface   = $("info-iface");
  const infoCustIp  = $("info-cust-ip");
  const infoOurIp   = $("info-our-ip");
  const summary     = $("summary");
  const sumOk       = $("sum-ok");
  const sumWarn     = $("sum-warn");
  const sumErr      = $("sum-err");
  const sumTotal    = $("sum-total");
  const term        = $("terminal");
  const cmdLine     = $("cmd-line");
  const clearBtn    = $("clear-btn");

  // ----- App state -----
  /** @type {{customer_id:string, customer_name:string, router_ip:string, interface:string, customer_ip:string, our_ip:string} | null} */
  let customer = null;
  let busy = false;

  // ----- Helpers -----
  function setBusy(b) {
    busy = b;
    [resolveBtn, runBtn, diagnoseBtn, custInput, targetInput].forEach((el) => (el.disabled = b));
  }

  function termClear() {
    term.textContent = "";
  }
  function termAppend(text, cls) {
    const span = document.createElement("span");
    span.className = "ln" + (cls ? " " + cls : "");
    span.textContent = text + "\n";
    term.appendChild(span);
    term.scrollTop = term.scrollHeight;
  }
  function termBanner(text) { termAppend(text, "banner"); }

  async function api(path, body) {
    const res = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      let detail = res.statusText;
      try { detail = (await res.json()).detail || detail; } catch (_) { /* */ }
      throw new Error(`${res.status} ${detail}`);
    }
    return res.json();
  }

  function getAction() {
    const el = document.querySelector('input[name="action"]:checked');
    return el ? el.value : "ping";
  }

  function actionLabel(a) {
    return ({
      ping: "Ping",
      traceroute: "Traceroute",
      interface_status: "Interface status",
      link_diagnose: "Link diagnosis",
      arp: "ARP table",
      route: "Routing table",
    })[a] || a;
  }

  // ----- Step 1: resolve customer -----
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (busy) return;
    const cid = custInput.value.trim();
    if (!cid) return;

    termClear();
    termBanner(`→ Resolving ${cid}…`);
    setBusy(true);
    try {
      const rec = await api("/api/resolve", { customer_id: cid });
      customer = rec;
      infoName.textContent   = rec.customer_name;
      infoId.textContent     = rec.customer_id;
      infoRouter.textContent = rec.router_ip;
      infoIface.textContent  = rec.interface;
      infoCustIp.textContent = rec.customer_ip || "—";
      infoOurIp.textContent  = rec.our_ip      || "—";
      infoEmpty.hidden  = true;
      infoCard.hidden   = false;
      runBtn.disabled   = false;
      diagnoseBtn.disabled = false;
      termBanner(`✔ ${rec.customer_name} → ${rec.router_ip} : ${rec.interface}`);
      summary.hidden = true;
    } catch (err) {
      customer = null;
      infoEmpty.hidden = false;
      infoCard.hidden  = true;
      runBtn.disabled  = true;
      diagnoseBtn.disabled = true;
      termAppend(`✘ ${err.message}`, "sev-error");
    } finally {
      setBusy(false);
    }
  });

  // ----- Step 3: run troubleshoot -----
  async function runAction(action) {
    if (busy || !customer) return;
    const target = targetInput.value.trim();

    // Sync the radio group with whatever action is running
    const radio = document.querySelector(`input[name="action"][value="${action}"]`);
    if (radio) radio.checked = true;

    termBanner(`→ ${actionLabel(action)} on ${customer.router_ip} (${customer.interface})`);
    setBusy(true);
    try {
      const data = await api("/api/troubleshoot", {
        customer_id: customer.customer_id,
        action,
        target,
      });
      cmdLine.textContent = `$ ${data.command}`;
      // Banner + command echo
      termAppend(`$ ${data.command}`, "cmd");
      // Colourised output lines
      for (const ln of data.lines) {
        termAppend(ln.text, "sev-" + ln.severity);
      }
      // Summary pills
      sumOk.textContent    = data.summary.ok;
      sumWarn.textContent  = data.summary.warning;
      sumErr.textContent   = data.summary.error;
      sumTotal.textContent = data.summary.total;
      summary.hidden = false;
    } catch (err) {
      termAppend(`✘ ${err.message}`, "sev-error");
    } finally {
      setBusy(false);
    }
  }

  runBtn.addEventListener("click", () => runAction(getAction()));

  // One-click "why is this customer down?" — runs the full link-diagnose battery
  diagnoseBtn.addEventListener("click", () => {
    if (!customer) return;
    targetInput.value = "";   // ping target is baked into the diagnose action
    runAction("link_diagnose");
  });

  clearBtn.addEventListener("click", () => {
    termClear();
    cmdLine.textContent = "—";
    summary.hidden = true;
  });

  // ----- Pre-fill for quick testing -----
  custInput.value = "cust-2001";
})();
