// Project bitrate targets take precedence over CRF; previews may explicitly clear them.
export function videoRateArgs(video) {
  const args = video.bitrate ? ['-b:v', String(video.bitrate)] : ['-crf', String(video.crf)];
  for (const key of ['maxrate', 'bufsize']) if (video[key]) args.push('-' + key, String(video[key]));
  return args;
}
