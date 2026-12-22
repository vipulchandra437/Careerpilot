export type RoadmapPollStatus = 'ready' | 'failed' | 'generating' | string | undefined;

export type RoadmapPollSnapshot = {
  version?: string;
  status?: RoadmapPollStatus;
  milestones?: unknown[];
  error?: string | null;
};

export type PollDecision = 'continue' | 'done' | 'failed';

/**
 * Decide whether roadmap regeneration polling should continue.
 * Pure logic used by the roadmap page polling loop.
 */
export function roadmapPollDecision(
  previousVersion: string | undefined,
  next: RoadmapPollSnapshot | null | undefined,
): PollDecision {
  if (!next) return 'continue';
  const versionChanged = next.version !== previousVersion;
  // A same-version snapshot is the pre-regeneration roadmap; keep polling.
  if (!versionChanged) return 'continue';
  if (next.status === 'failed') return 'failed';
  if (next.status === 'ready') return 'done';
  if ((next.milestones?.length ?? 0) > 0) return 'done';
  if (next.status && next.status !== 'generating') return 'done';
  return 'continue';
}
