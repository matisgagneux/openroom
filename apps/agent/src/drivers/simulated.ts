import type { MeetingTarget } from '#protocol';
import type { MeetingDriver } from './types.ts';

/** Driver with no browser and no hardware: for development, demos and tests. */
export class SimulatedDriver implements MeetingDriver {
  readonly name = 'simulated';
  readonly log: string[] = [];
  onCallEnded?: (reason: string) => void;
  private readonly delayMs: number;

  constructor(options: { delayMs?: number } = {}) {
    this.delayMs = options.delayMs ?? 300;
  }

  private async record(entry: string): Promise<void> {
    this.log.push(entry);
    if (this.delayMs > 0) await new Promise((r) => setTimeout(r, this.delayMs));
  }

  async start() { await this.record('start'); }
  async join(target: MeetingTarget) { await this.record(`join ${target.platform} ${target.joinUrl}`); }
  async leave() { await this.record('leave'); }
  async setMic(muted: boolean) { await this.record(`mic ${muted ? 'muted' : 'on'}`); }
  async setCamera(off: boolean) { await this.record(`camera ${off ? 'off' : 'on'}`); }
  async setVolume(volume: number) { await this.record(`volume ${volume}`); }
  async stop() { await this.record('stop'); }

  /** Test helper: pretend the host ended the meeting. */
  simulateRemoteEnd(reason = 'Meeting ended by host') {
    this.onCallEnded?.(reason);
  }
}
