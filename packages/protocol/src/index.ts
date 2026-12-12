/**
 * OpenRoom protocol: the shared language between the room agent and every
 * screen that talks to it (TV display, table controller, door panel, and later
 * the fleet console). Kept dependency-free on purpose.
 */

export const PROTOCOL_VERSION = 1;

export type Platform = 'zoom' | 'teams' | 'meet' | 'jitsi' | 'webex';

export type CallPhase = 'idle' | 'joining' | 'in-call' | 'leaving' | 'error';

export interface MeetingTarget {
  platform: Platform;
  /** URL that the room will actually open (may differ from what the user typed). */
  joinUrl: string;
  /** Human-friendly label, e.g. "Zoom 123 456 7890". */
  label: string;
  meetingId?: string;
}

export interface CallState {
  phase: CallPhase;
  target?: MeetingTarget;
  micMuted: boolean;
  cameraOff: boolean;
  /** 0–100 */
  volume: number;
  startedAt?: string;
  error?: string;
}

export interface RoomInfo {
  id: string;
  name: string;
  version: string;
  driver: string;
}

export interface RoomState {
  protocol: typeof PROTOCOL_VERSION;
  room: RoomInfo;
  call: CallState;
  updatedAt: string;
}

/** Commands sent by a controller to the room. */
export type Command =
  | { type: 'join'; input: string }
  | { type: 'leave' }
  | { type: 'set-mic'; muted: boolean }
  | { type: 'set-camera'; off: boolean }
  | { type: 'set-volume'; volume: number };

export type CommandResult = { ok: true; state: RoomState } | { ok: false; error: string };

const MAX_INPUT_LENGTH = 2048;

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

/**
 * Validates untrusted JSON coming from a controller. Returns a typed command
 * or a human-readable error. Never throws.
 */
export function parseCommand(raw: unknown): { ok: true; command: Command } | { ok: false; error: string } {
  if (!isObject(raw) || typeof raw.type !== 'string') {
    return { ok: false, error: 'Command must be an object with a "type" field.' };
  }
  switch (raw.type) {
    case 'join': {
      if (typeof raw.input !== 'string' || raw.input.trim() === '') {
        return { ok: false, error: '"join" needs a non-empty "input" (link or meeting ID).' };
      }
      if (raw.input.length > MAX_INPUT_LENGTH) {
        return { ok: false, error: '"input" is too long.' };
      }
      return { ok: true, command: { type: 'join', input: raw.input.trim() } };
    }
    case 'leave':
      return { ok: true, command: { type: 'leave' } };
    case 'set-mic':
      if (typeof raw.muted !== 'boolean') return { ok: false, error: '"set-mic" needs a boolean "muted".' };
      return { ok: true, command: { type: 'set-mic', muted: raw.muted } };
    case 'set-camera':
      if (typeof raw.off !== 'boolean') return { ok: false, error: '"set-camera" needs a boolean "off".' };
      return { ok: true, command: { type: 'set-camera', off: raw.off } };
    case 'set-volume': {
      const v = raw.volume;
      if (typeof v !== 'number' || !Number.isFinite(v) || v < 0 || v > 100) {
        return { ok: false, error: '"set-volume" needs a number "volume" between 0 and 100.' };
      }
      return { ok: true, command: { type: 'set-volume', volume: Math.round(v) } };
    }
    default:
      return { ok: false, error: `Unknown command type "${raw.type}".` };
  }
}
