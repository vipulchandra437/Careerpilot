import { describe, it, expect } from 'vitest';
import { roadmapPollDecision } from './roadmap-polling';

describe('roadmapPollDecision', () => {
  it('continues when next snapshot is missing', () => {
    expect(roadmapPollDecision('v1.0', null)).toBe('continue');
  });

  it('continues when old ready roadmap has same version (regeneration not committed yet)', () => {
    expect(roadmapPollDecision('v1.0', { version: 'v1.0', status: 'ready', milestones: [{ id: 'm1' }] })).toBe('continue');
  });

  it('continues when old failed roadmap has same version (pre-regeneration snapshot)', () => {
    // Same-version means regeneration has not written a new version yet.
    expect(roadmapPollDecision('v1.0', { version: 'v1.0', status: 'failed', error: 'old' })).toBe('continue');
  });

  it('fails when current generation reports failed', () => {
    expect(roadmapPollDecision('v1.0', { version: 'v2.0', status: 'failed', error: 'boom' })).toBe('failed');
  });

  it('done when new version is ready', () => {
    expect(roadmapPollDecision('v1.0', { version: 'v2.0', status: 'ready', milestones: [] })).toBe('done');
  });

  it('done for valid zero-gap ready result (new version, no milestones)', () => {
    expect(roadmapPollDecision('v1.0', { version: 'v2.0', status: 'ready', milestones: [] })).toBe('done');
  });

  it('continues while generating new version', () => {
    expect(roadmapPollDecision('v1.0', { version: 'v2.0', status: 'generating', milestones: [] })).toBe('continue');
  });

  it('done when no previous version and ready roadmap appears', () => {
    expect(roadmapPollDecision(undefined, { version: 'v1.0', status: 'ready', milestones: [{ id: 'm1' }] })).toBe('done');
  });

  it('fails when no previous version but generation failed', () => {
    expect(roadmapPollDecision(undefined, { version: 'v1.0', status: 'failed', error: 'nope' })).toBe('failed');
  });

  it('continues for same-version generating snapshot', () => {
    expect(roadmapPollDecision('v1.0', { version: 'v1.0', status: 'generating' })).toBe('continue');
  });
});
