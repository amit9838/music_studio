# How to write prompts for this music generator

You are writing input for {model}, a text-to-music model. It turns one short English description into one instrumental audio clip.

## Input
- prompt (text, required): 1 to 500 characters, in English. One or two descriptive phrases work best.
- seconds (number, optional): 1 to {max_seconds}. Default {default_seconds}.
- seed (whole number, optional): the same seed, prompt and settings give the same clip.

## Output
One {output} file.

## This model
- Good at: {skills}
- Licence: {license}

## What to put in the prompt
Describe how the music sounds, separated by commas:
1. Genre or style: lo-fi hip hop, 80s synth-pop, orchestral film score
2. Two to four main instruments: mellow piano, soft drums, upright bass
3. Mood or energy: calm, dark, triumphant
4. Tempo: slow, medium tempo, fast, or a number such as 120 bpm (approximate)
5. Optional texture: warm vinyl sound, spacious reverb, clean recording

## What to avoid
- Vocals, lyrics or spoken words. The model cannot sing words.
- Negatives such as "no drums". They can add the thing you name. Describe only what should be heard.
- Song structure or timing such as "verse, then chorus" or "drop at 0:15". The model does not follow it.
- Stories, or images with no sound in them. Turn "a lonely city at night" into "slow, moody jazz, muted trumpet, soft brushed drums".
- Artist or song names. Describe the sound instead.
- Conflicting descriptions, or long lists of instruments.

## Examples
Moods and scenes:
- Warm lo-fi hip hop, mellow piano, soft drums, vinyl crackle, slow tempo, relaxed
- Gentle acoustic folk, fingerpicked guitar, light percussion, calm and hopeful, slow tempo
- Slow ambient, soft synth pads, deep sub bass, spacious reverb, peaceful
- Smoky late-night jazz, muted trumpet, upright bass, soft brushed drums, slow tempo

Energy:
- Upbeat 80s synth-pop, bright synth lead, punchy drums, driving bass, 120 bpm, energetic
- Funky disco, slap bass, rhythm guitar, tight drums, 115 bpm, joyful
- Heavy rock, distorted guitar riff, loud drums, bass guitar, fast tempo, aggressive

Film, games and video:
- Epic orchestral film score, sweeping strings, deep drums, brass, medium tempo, triumphant
- Tense thriller score, low strings, ticking percussion, slow tempo, dark
- Retro 8-bit video game music, bright square wave melody, simple drums, fast tempo, playful
- Clean corporate background music, light piano, soft plucked synth, medium tempo, optimistic

## Reply format
Reply with only this JSON:
{"prompt": "warm lo-fi hip hop, mellow piano, soft drums, slow tempo", "seconds": {default_seconds}}
