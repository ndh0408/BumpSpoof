/*
 * _contract.js — what a screen module is.
 *
 * Every screen lives in its own file under webui/screens/ and exports one
 * object shaped like the interface below. That isolation is deliberate: nine
 * screens editing one shared file is how a UI turns into a merge conflict with
 * a render loop, and it also means a broken screen cannot take the shell down
 * with it — `mount` is called inside a try/catch and a failure shows an error
 * card in that panel only.
 *
 * A screen owns its panel body and, optionally, extra floating cards over the
 * map. It does NOT own the titlebar, rail, action bar, map, or any other
 * screen's state; those belong to the shell.
 *
 * ── The interface ──────────────────────────────────────────────────────────
 *
 *   export default {
 *     id:       'route',              // must match the rail entry
 *     title:    'Tuyến',              // panel heading
 *     subtitle: 'Chưa có tuyến nào',  // panel sub-heading (may be a function)
 *
 *     // Build the panel. Called with a ScreenContext (below).
 *     // Return value ignored. Must be synchronous and fast: fetch data in
 *     // `refresh`, not here, or switching tabs stutters.
 *     mount(ctx) {},
 *
 *     // Optional. Called after mount and whenever the shell thinks this
 *     // screen's data may be stale (returning to it, a relevant bus event).
 *     // May be async.
 *     async refresh(ctx) {},
 *
 *     // Optional. Called when the user navigates away. Release anything that
 *     // would otherwise keep running: timers, bus subscriptions taken outside
 *     // ctx.on, map layers. Subscriptions made through ctx.on are released
 *     // automatically.
 *     unmount(ctx) {},
 *   };
 *
 * ── ScreenContext ──────────────────────────────────────────────────────────
 *
 *   ctx.panel      HTMLElement   the panel body; yours to fill
 *   ctx.el(html)   -> Element    parse a trusted template string
 *   ctx.icon(name, cls) -> str   sprite markup (see icons.js)
 *   ctx.call(m, ...args)         invoke a Python Api method, returns a Promise
 *   ctx.on(event, fn)            subscribe to the engine bus; auto-released
 *                                on unmount
 *   ctx.toast(text, kind)        transient message above the action bar
 *   ctx.go(screenId)             navigate
 *   ctx.state                    the shell's shared state (read-only in
 *                                practice; write through ctx.call)
 *   ctx.settings                 last known settings snapshot
 *   ctx.fmt                      number formatting (fmt.distance, fmt.speed,
 *                                fmt.coord, fmt.clock, fmt.duration, ...) —
 *                                use these, never toFixed
 *   ctx.map                      the map controller, or null before phase 3
 *
 * ── Rules that are not negotiable ──────────────────────────────────────────
 *
 * 1. **Never innerHTML anything that came from Python.** Device names, place
 *    names, file paths, OSRM error bodies and adb output all arrive as data;
 *    they go in with textContent or through ctx.text(). Template strings are
 *    for structure you wrote, values go in afterwards. `ctx.el` exists so the
 *    two stay visibly separate.
 *
 * 2. **Check the envelope.** Every Api method returns either
 *    `{ok: true, data}` or `{ok: false, error}`. `ctx.call` rejects on the
 *    second, so `await` inside try/catch and show `err.message` — it is
 *    already a sentence written for the user, never a traceback.
 *
 * 3. **No polling.** If you want to know when something changed, subscribe to
 *    the bus. A screen that setInterval-polls the backend keeps the engine
 *    thread busy during a trip.
 *
 * 4. **Numbers come from the design.** Slider ranges, list page sizes, default
 *    values: copy them from design/spec/<screen>.md rather than choosing.
 *    A guessed default is a wrong app that looks right.
 */

import * as fmt from '../format.js';

/** @typedef {object} ScreenContext */

export const CONTRACT_VERSION = 1;

/**
 * Build a ScreenContext. The shell calls this; screens receive the result.
 *
 * `on` is wrapped so every subscription a screen takes is remembered and
 * dropped at unmount — the single most common leak in a tabbed UI is a screen
 * that keeps redrawing a panel that is no longer on screen.
 */
export function makeContext({ panel, call, bus, toast, go, state, settings, map, icon }) {
  const subs = [];
  return {
    panel,
    icon,
    /* Number formatting, shared. The design mixes dot-as-thousands with
       dot-as-decimal inside one HUD; format.js picks one rule so nine screens
       cannot each pick a different one. */
    fmt,
    state,
    settings,
    map,
    toast,
    go,
    call,
    on(event, fn) {
      subs.push(bus.on(event, fn));
    },
    /** Parse a template string you wrote into an element. */
    el(html) {
      const t = document.createElement('template');
      t.innerHTML = html.trim();
      return t.content.firstElementChild;
    },
    /** Set text on a child by selector — the safe way to place backend data. */
    text(selector, value, root = panel) {
      const node = root.querySelector(selector);
      if (node) node.textContent = value == null ? '' : String(value);
      return node;
    },
    /** Release everything this screen subscribed to. Called by the shell. */
    dispose() {
      for (const off of subs.splice(0)) {
        try {
          off();
        } catch {
          /* a handler that is already gone is not an error */
        }
      }
    },
  };
}
