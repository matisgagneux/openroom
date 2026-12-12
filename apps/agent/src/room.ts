import { EventEmitter } from 'node:events';
import { PROTOCOL_VERSION, type Command, type CommandResult, type RoomInfo, type RoomState } from '#protocol';
import { resolveMeeting, type ResolveOptions } from '#connectors';
import type { MeetingDriver } from './drivers/types.ts';

/**
 * The room: single source of truth for what is happening in the meeting room.
 * Every screen reads this state; every action goes through apply().
 * Commands are serialised so two people tapping at once can't interleave.
 */
export class Room extends EventEmitter<{ change: [RoomState] }> {
  private state: RoomState;
  private queue: Promise<unknown> = Promise.resolve();
  private readonly driver: MeetingDriver;
  private readonly resolveOptions: ResolveOptions;

  constructor(info: Omit<RoomInfo, 'driver'>, driver: MeetingDriver, resolveOptions: ResolveOptions = {}) {
    super();
    this.driver = driver;
    this.resolveOptions = resolveOptions;
    this.state = {
      protocol: PROTOCOL_VERSION,
      room: { ...info, driver: driver.name },
      call: { phase: 'idle', micMuted: false, cameraOff: false, volume: 60 },
      updatedAt: new Date().toISOString(),
    };
    driver.onCallEnded = (reason) => {
      if (this.state.call.phase === 'in-call' || this.state.call.phase === 'joining') {
        this.update({ call: { ...this.idleCall(), error: reason } });
      }
    };
  }

  getState(): RoomState {
    return structuredClone(this.state);
  }

  apply(command: Command): Promise<CommandResult> {
    const run = this.queue.then(() => this.execute(command));
    this.queue = run.catch(() => undefined);
    return run;
  }

  private idleCall() {
    const { micMuted, cameraOff, volume } = this.state.call;
    return { phase: 'idle' as const, micMuted, cameraOff, volume };
  }

  private update(patch: Partial<RoomState>) {
    this.state = { ...this.state, ...patch, updatedAt: new Date().toISOString() };
    this.emit('change', this.getState());
  }

  private ok(): CommandResult {
    return { ok: true, state: this.getState() };
  }

  private async execute(command: Command): Promise<CommandResult> {
    const call = this.state.call;
    try {
      switch (command.type) {
        case 'join': {
          if (call.phase === 'in-call' || call.phase === 'joining') {
            return { ok: false, error: 'The room is already in a meeting. Leave it first.' };
          }
          const resolved = resolveMeeting(command.input, this.resolveOptions);
          if (!resolved.ok) return { ok: false, error: resolved.message };
          this.update({ call: { ...this.idleCall(), phase: 'joining', target: resolved.target } });
          await this.driver.join(resolved.target);
          this.update({ call: { ...this.state.call, phase: 'in-call', startedAt: new Date().toISOString() } });
          return this.ok();
        }
        case 'leave': {
          if (call.phase === 'idle') return this.ok();
          this.update({ call: { ...call, phase: 'leaving' } });
          await this.driver.leave();
          this.update({ call: this.idleCall() });
          return this.ok();
        }
        case 'set-mic':
          await this.driver.setMic(command.muted);
          this.update({ call: { ...this.state.call, micMuted: command.muted } });
          return this.ok();
        case 'set-camera':
          await this.driver.setCamera(command.off);
          this.update({ call: { ...this.state.call, cameraOff: command.off } });
          return this.ok();
        case 'set-volume':
          await this.driver.setVolume(command.volume);
          this.update({ call: { ...this.state.call, volume: command.volume } });
          return this.ok();
      }
    } catch (err) {
      const message = err instanceof Error ? err.message : String(err);
      this.update({ call: { ...this.idleCall(), phase: 'error', error: message } });
      return { ok: false, error: message };
    }
  }
}
