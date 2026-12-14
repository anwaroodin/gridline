// A JSON file from /data, fetched once per visit after the page has loaded. Pages that use
// it are built with no data, so the first render in the browser matches the built HTML.
import { useEffect, useState } from "react";

const cache = new Map<string, Promise<unknown>>();

export function useJson<T>(url: string | null): { data?: T; error?: string } {
  const [state, setState] = useState<{ data?: T; error?: string; url?: string }>({});
  useEffect(() => {
    if (!url) return;
    if (!cache.has(url)) {
      const p = fetch(url).then((r) => {
        if (!r.ok) throw new Error(`${url}: ${r.status}`);
        return r.json();
      });
      p.catch(() => cache.delete(url)); // a failed load can be retried
      cache.set(url, p);
    }
    let live = true;
    cache.get(url)!.then(
      (data) => live && setState({ data: data as T, url }),
      (e: Error) => live && setState({ error: e.message, url }),
    );
    return () => {
      live = false;
    };
  }, [url]);
  // a stale answer for another address is not shown
  return state.url === url ? state : {};
}
