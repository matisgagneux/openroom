import type { MeetingTarget } from '#protocol';

/**
 * A driver is what actually puts a meeting on the TV. The room logic never
 * talks to a browser or to hardware directly: it goes through this interface,
 * so the whole agent can run in "simulated" mode on a laptop or in CI.
 */
export interface MeetingDriver {
  readonly name: string;
  start(): Promise<void>;
  join(target: MeetingTarget): Promise<void>;
  leave(): Promise<void>;
  setMic(muted: boolean): Promise<void>;
  setCamera(off: boolean): Promise<void>;
  setVolume(volume: number): Promise<void>;
  stop(): Promise<void>;
  /** Called by the driver when the call ends on its own (host ended it, crash…). */
  onCallEnded?: (reason: string) => void;
}
