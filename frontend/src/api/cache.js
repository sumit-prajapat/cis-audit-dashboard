/** Last answer of each GET request, so a page can show something while it loads fresh data. */
const entries = new Map()

export const readCache = url => entries.get(url)
export const writeCache = (url, data) => entries.set(url, { data, at: Date.now() })
export const clearCache = () => entries.clear()
