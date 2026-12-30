// Keep the last observed state per thread in memory. Compare hosts separately
// so that a peer outage never clears its history or silences local alerts.
function changes(history, groups, completions) {
    const alerts = []
    for (const host of groups) {
        const prior = history.get(host.id)
        const states = prior ? prior.states : new Map()
        const rows = host.rows
        for (const row of rows) {
            if (!row.link) continue
            const old = states.get(row.link)
            const event = row.event || row.at || 0
            states.delete(row.link)
            states.set(row.link, { reason: row.reason, event: event })
            if (!prior || (old && old.reason === row.reason && old.event === event)) continue
            // Older rows can enter the visible window as other threads settle.
            if (!old && row.at && row.at < prior.newest) continue
            if (["reply", "approval", "waiting", "failed", "interrupted"].includes(row.reason)
                || (completions && row.reason === "done")) alerts.push(row)
        }
        while (states.size > 500) states.delete(states.keys().next().value)
        history.set(host.id, { states: states, newest: Math.max(0, ...rows.map(r => r.at || 0)) })
    }
    return alerts
}
