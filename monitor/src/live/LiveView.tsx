import { useEffect, useState } from "react";
import { loadLive } from "../data/loadFeed";

export function LiveView() {
  const [feed, setFeed] = useState<unknown | null | undefined>(undefined);

  useEffect(() => {
    let cancelled = false;
    loadLive().then((value) => {
      if (!cancelled) {
        setFeed(value);
      }
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return (
    <section className="live">
      <h1>Live run</h1>
      {feed === undefined ? <p className="muted">Looking for the feed.</p> : null}
      {feed === null ? (
        <p className="waiting">The feed is not published yet.</p>
      ) : null}
      {feed ? <p>A live file is present. The reader view is not filled in yet.</p> : null}
    </section>
  );
}
