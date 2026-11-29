import { create } from 'zustand';
import type { Signal } from './types';

export interface WaveSourceLane {
  signal: Signal;
  parents: string[];
  wave: string;
  from: number;
  /** Number of canvas cells represented by this literal, including repeats. */
  cellCount: number;
}

export interface WaveSourceCell {
  lane: WaveSourceLane;
  step: number;
}

/** Transient link between the mounted editor and the canvas. */
export const useWaveSourceGuide = create<{
  cell: WaveSourceCell | null;
  selectInSource: ((id: string | null, step: number | null) => void) | null;
}>(() => ({ cell: null, selectInSource: null }));
