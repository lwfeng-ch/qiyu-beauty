/** Small, uncompressed ZIP for the current preview. PNG and MP4 are already compressed.
 * All entry names are fixed here. No paths are taken from user input or store records.
 */
const encoder = new TextEncoder()
const checksums = Uint32Array.from({ length: 256 }, (_, n) => {
  let value = n
  for (let j = 0; j < 8; j++) value = (value >>> 1) ^ (value & 1 ? 0xedb88320 : 0)
  return value >>> 0
})

function crc32(data: Uint8Array) {
  let value = 0xffffffff
  for (const byte of data) value = checksums[(value ^ byte) & 255] ^ (value >>> 8)
  return (value ^ 0xffffffff) >>> 0
}

type Captions = Record<'dy' | 'wx' | 'xhs' | 'moment', string>

export async function promoBundle(poster: File, clip: File, captions: Captions, project: string) {
  const entries: [string, Blob][] = [
    ['护理海报.png', poster], ['护理短片.mp4', clip],
    ['抖音.txt', copy(captions.dy)], ['视频号.txt', copy(captions.wx)],
    ['小红书.txt', copy(captions.xhs)], ['朋友圈.txt', copy(captions.moment)],
    ['发布前请核对.txt', copy([
      '栖屿美业推广备稿', project,
      '本资料包仅用于核对，未提交至任何平台。',
      '请逐项复核门店、项目、价格、时间、素材使用权及账号。项目变更后须重新制作。',
      '请按平台要求声明生成内容，保留画面上的标识。发布后请在平台查看审核状态。',
    ].join('\n'))],
  ]
  function copy(text: string) {
    return new Blob(['\uFEFF', text.replace(/\r?\n/g, '\r\n')], { type: 'text/plain;charset=utf-8' })
  }
  // ZIP32 local header and central directory share the version/flags through filename length.
  const parts: BlobPart[] = []
  const directory: BlobPart[] = []
  let offset = 0
  let directoryBytes = 0
  const now = new Date()
  const stamp = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate()
  const time = now.getHours() << 11 | now.getMinutes() << 5 | now.getSeconds() >> 1
  for (const [filename, data] of entries) {
    if (data.size > 64 * 1024 * 1024) throw new Error('素材过大，请分开下载。')
    const name = encoder.encode(filename)
    const header = new DataView(new ArrayBuffer(30))
    header.setUint32(0, 0x04034b50, true)
    header.setUint16(4, 20, true)
    header.setUint16(6, 0x800, true) // UTF-8
    header.setUint16(10, time, true)
    header.setUint16(12, stamp, true)
    header.setUint32(14, crc32(new Uint8Array(await data.arrayBuffer())), true)
    header.setUint32(18, data.size, true)
    header.setUint32(22, data.size, true)
    header.setUint16(26, name.length, true)
    parts.push(header.buffer, name, data)
    const record = new DataView(new ArrayBuffer(46))
    record.setUint32(0, 0x02014b50, true)
    record.setUint16(4, 20, true)
    new Uint8Array(record.buffer, 6, 26).set(new Uint8Array(header.buffer, 4, 26))
    record.setUint32(42, offset, true)
    directory.push(record.buffer, name)
    offset += header.byteLength + name.length + data.size
    directoryBytes += record.byteLength + name.length
  }
  const end = new DataView(new ArrayBuffer(22))
  end.setUint32(0, 0x06054b50, true)
  end.setUint16(8, entries.length, true)
  end.setUint16(10, entries.length, true)
  end.setUint32(12, directoryBytes, true)
  end.setUint32(16, offset, true)
  return new Blob([...parts, ...directory, end.buffer], { type: 'application/zip' })
}
