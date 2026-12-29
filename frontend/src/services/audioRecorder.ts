const OUTPUT_SAMPLE_RATE = 16_000;

type PcmChunkHandler = (chunk: ArrayBuffer) => void;

/**
 * Streaming-Linear-Resampler von der AudioContext-Rate auf 16 kHz.
 * Der letzte unvollständige Interpolationsschritt wird in den nächsten
 * AudioBuffer carried, damit auch Chunk-Grenzen keine Sprünge erzeugen.
 */
class Pcm16Resampler {
  private inputBase = 0;
  private nextInputIndex = 0;
  private previousSample: number | null = null;

  reset(): void {
    this.inputBase = 0;
    this.nextInputIndex = 0;
    this.previousSample = null;
  }

  resample(samples: Float32Array, inputRate: number): Float32Array {
    if (samples.length === 0) {
      return new Float32Array(0);
    }
    const ratio = inputRate / OUTPUT_SAMPLE_RATE;
    const start = this.inputBase;
    const end = start + samples.length;
    const output: number[] = [];

    while (this.nextInputIndex < end) {
      const index = Math.floor(this.nextInputIndex);
      const fraction = this.nextInputIndex - index;
      let left: number;
      let right: number;

      if (index === start - 1) {
        // Interpolation zwischen letztem Sample des vorherigen und erstem Sample.
        if (this.previousSample === null) {
          break;
        }
        left = this.previousSample;
        right = samples[0];
      } else {
        const localIndex = index - start;
        if (localIndex < 0 || localIndex >= samples.length) {
          break;
        }
        left = samples[localIndex];
        if (localIndex + 1 < samples.length) {
          right = samples[localIndex + 1];
        } else if (fraction === 0) {
          right = left;
        } else {
          // Das nächste Sample liegt im folgenden Buffer; später fortsetzen.
          break;
        }
      }

      output.push(left + (right - left) * fraction);
      this.nextInputIndex += ratio;
    }

    this.inputBase = end;
    this.previousSample = samples[samples.length - 1];
    return Float32Array.from(output);
  }
}

/** Nimmt Mikrofonaudio auf und liefert little-endian PCM16 mit 16 kHz. */
export class BrowserPcmRecorder {
  private stream: MediaStream | null = null;
  private context: AudioContext | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private processor: ScriptProcessorNode | null = null;
  private mute: GainNode | null = null;
  private resampler = new Pcm16Resampler();

  async start(onChunk: PcmChunkHandler): Promise<void> {
    await this.stop();
    this.resampler.reset();
    if (typeof window !== 'undefined' && !window.isSecureContext) {
      throw new Error(
        'Mikrofonzugriff erfordert HTTPS oder localhost. Bitte die Seite über https:// oder http://localhost öffnen.'
      );
    }
    if (!navigator.mediaDevices?.getUserMedia) {
      throw new Error('Mikrofonzugriff wird von diesem Browser nicht unterstützt.');
    }

    try {
      this.stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          channelCount: 1,
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true
        },
        video: false
      });
    } catch (error) {
      const name = error && typeof error === 'object' && 'name' in error ? String(error.name) : '';
      if (name === 'NotAllowedError' || name === 'SecurityError') {
        throw new Error(
          'Mikrofonzugriff wurde blockiert. Bitte erlaube den Zugriff in den Browser-Einstellungen und lade die Seite neu.'
        );
      }
      if (name === 'NotFoundError' || name === 'DevicesNotFoundError') {
        throw new Error('Es wurde kein Mikrofon gefunden. Bitte prüfe die Audioeinstellungen deines Browsers.');
      }
      if (name === 'NotReadableError' || name === 'TrackStartError') {
        throw new Error('Das Mikrofon konnte nicht geöffnet werden. Es ist möglicherweise durch eine andere Anwendung belegt.');
      }
      throw error;
    }

    try {
      try {
        this.context = new AudioContext({ sampleRate: OUTPUT_SAMPLE_RATE });
      } catch {
        // Manche Browser unterstützen nur ihre native Kontextrate.
        this.context = new AudioContext();
      }
      if (this.context.state === 'suspended') {
        await this.context.resume();
      }
      this.source = this.context.createMediaStreamSource(this.stream);
      this.processor = this.context.createScriptProcessor(4096, 1, 1);
      this.mute = this.context.createGain();
      this.mute.gain.value = 0;

      this.source.connect(this.processor);
      this.processor.connect(this.mute);
      this.mute.connect(this.context.destination);
      this.processor.onaudioprocess = (event) => {
        const input = event.inputBuffer;
        const channelCount = input.numberOfChannels;
        const frameCount = input.length;
        const mono = new Float32Array(frameCount);
        for (let frame = 0; frame < frameCount; frame += 1) {
          let sample = 0;
          for (let channel = 0; channel < channelCount; channel += 1) {
            sample += input.getChannelData(channel)[frame];
          }
          mono[frame] = channelCount > 0 ? sample / channelCount : 0;
        }

        const resampled = this.resampler.resample(mono, input.sampleRate);
        if (resampled.length === 0) {
          return;
        }
        const buffer = new ArrayBuffer(resampled.length * 2);
        const view = new DataView(buffer);
        for (let frame = 0; frame < resampled.length; frame += 1) {
          const sample = Math.max(-1, Math.min(1, resampled[frame]));
          const pcm = sample < 0 ? sample * 0x8000 : sample * 0x7fff;
          view.setInt16(frame * 2, pcm, true);
        }
        onChunk(buffer);
      };
    } catch (error) {
      await this.stop();
      throw error;
    }
  }

  async stop(): Promise<void> {
    if (this.processor) {
      this.processor.onaudioprocess = null;
      this.processor.disconnect();
    }
    this.source?.disconnect();
    this.mute?.disconnect();
    this.stream?.getTracks().forEach((track) => track.stop());

    const context = this.context;
    this.processor = null;
    this.source = null;
    this.mute = null;
    this.stream = null;
    this.context = null;
    this.resampler.reset();
    if (context && context.state !== 'closed') {
      try {
        await context.close();
      } catch {
        // Das Schließen kann nach einem bereits geschlossenen Kontext fehlschlagen.
      }
    }
  }
}
