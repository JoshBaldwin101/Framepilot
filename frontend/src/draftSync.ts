export type DraftRecord = Record<string, unknown>;

export function shouldPreserveLocalDraft(localGeneration: number, ackedGeneration: number): boolean {
  return localGeneration !== ackedGeneration;
}

export function withPreservedDraft<T extends { draft: DraftRecord }>(
  incoming: T,
  localDraft: DraftRecord | undefined,
  preserveLocalDraft: boolean,
): T {
  if (!preserveLocalDraft || !localDraft) return incoming;
  return { ...incoming, draft: localDraft };
}
