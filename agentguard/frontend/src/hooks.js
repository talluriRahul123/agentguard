import { useCallback, useEffect, useRef, useState } from "react";

/** Load async data, and keep polling while `shouldPoll(data)` is true (used for runs in progress). */
export function useLoad(fn, deps, shouldPoll) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const fnRef = useRef(fn);
  fnRef.current = fn;

  const reload = useCallback(async () => {
    try {
      const result = await fnRef.current();
      setData(result);
      setError("");
      return result;
    } catch (e) {
      setError(e.message);
      return null;
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    let timer;
    const tick = async () => {
      const result = await reload();
      if (!cancelled && result && shouldPoll?.(result)) timer = setTimeout(tick, 1200);
    };
    setData(null);
    tick();
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return { data, error, reload };
}
