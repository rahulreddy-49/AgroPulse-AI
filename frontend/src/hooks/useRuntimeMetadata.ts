import { useCallback, useEffect, useRef, useState } from 'react';
import {
  createInitialRuntimeMetadata,
  fetchRuntimeMetadataSnapshot,
  type RuntimeMetadataSnapshot,
} from '../api/runtimeMetadata';
import api from '../api/service';

/**
 * Fetches dynamic runtime contracts (/health, /model-info, /market/coverage)
 * with request-sequence + AbortController cancellation and zero hardcoded fallbacks.
 */
export function useRuntimeMetadata(enabled: boolean = true) {
  const [snapshot, setSnapshot] = useState<RuntimeMetadataSnapshot>(createInitialRuntimeMetadata);
  const seqRef = useRef(0);
  const controllerRef = useRef<AbortController | null>(null);

  const refresh = useCallback(async () => {
    if (!enabled) return;
    controllerRef.current?.abort();
    const controller = new AbortController();
    controllerRef.current = controller;
    const reqSeq = ++seqRef.current;

    setSnapshot((prev) => ({
      ...prev,
      health: { ...prev.health, status: prev.health.data ? prev.health.status : 'loading', error: null },
      modelInfo: { ...prev.modelInfo, status: prev.modelInfo.data ? prev.modelInfo.status : 'loading', error: null },
      coverage: { ...prev.coverage, status: prev.coverage.data ? prev.coverage.status : 'loading', error: null },
    }));

    const next = await fetchRuntimeMetadataSnapshot(api, controller.signal);
    if (reqSeq !== seqRef.current || controller.signal.aborted) return;
    setSnapshot(next);
  }, [enabled]);

  useEffect(() => {
    if (!enabled) return;
    void refresh();
    return () => {
      seqRef.current += 1;
      controllerRef.current?.abort();
    };
  }, [enabled, refresh]);

  return {
    ...snapshot,
    refresh,
  };
}
