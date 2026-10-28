/** Decode any browser-recorded audio and re-encode it as 16-bit PCM mono WAV. */
export async function toWav(blob: Blob): Promise<Blob> {
  const ctx = new AudioContext()
  try {
    const buffer = await ctx.decodeAudioData(await blob.arrayBuffer())
    const { sampleRate, length, numberOfChannels } = buffer
    const mono = new Float32Array(length)
    for (let c = 0; c < numberOfChannels; c++) {
      const data = buffer.getChannelData(c)
      for (let i = 0; i < length; i++) mono[i] += data[i] / numberOfChannels
    }
    const out = new DataView(new ArrayBuffer(44 + length * 2))
    const write = (offset: number, text: string) =>
      [...text].forEach((ch, i) => out.setUint8(offset + i, ch.charCodeAt(0)))
    write(0, 'RIFF')
    out.setUint32(4, 36 + length * 2, true)
    write(8, 'WAVEfmt ')
    out.setUint32(16, 16, true)
    out.setUint16(20, 1, true)
    out.setUint16(22, 1, true)
    out.setUint32(24, sampleRate, true)
    out.setUint32(28, sampleRate * 2, true)
    out.setUint16(32, 2, true)
    out.setUint16(34, 16, true)
    write(36, 'data')
    out.setUint32(40, length * 2, true)
    for (let i = 0; i < length; i++) {
      const s = Math.max(-1, Math.min(1, mono[i]))
      out.setInt16(44 + i * 2, s < 0 ? s * 0x8000 : s * 0x7fff, true)
    }
    return new Blob([out], { type: 'audio/wav' })
  } finally {
    void ctx.close()
  }
}
