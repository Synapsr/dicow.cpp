# dicow.cpp

Who said what in a recording, including when people talk over each other.

This runs [DiCoW v3.3 large](https://huggingface.co/BUT-FIT/DiCoW_v3_3_large), a
version of Whisper by [BUT Speech@FIT](https://github.com/BUTSpeechFIT) that
listens to one speaker at a time, on a patched
[whisper.cpp](https://github.com/ggml-org/whisper.cpp). First a small model finds
who speaks when. Then DiCoW goes through the recording once per speaker, so two
people who speak at the same moment each get their own words.

## Try it

You need a Mac with Apple silicon and macOS 15 or later, the Command Line Tools
(`xcode-select --install`) and CMake (`brew install cmake`).

```bash
git clone https://github.com/Synapsr/dicow.cpp
cd dicow.cpp
./dicow --demo          # 30 seconds of a public meeting
./dicow audio.wav       # your own recording
```

The first run says what it is about to fetch, then downloads about 1.2 GB and
compiles whisper.cpp. On an M5 it took 8 minutes, nearly all of it the download.
Every download is pinned and checked by its sha256. Everything stays in this folder
(`build/` and `models/`), and your audio never leaves the machine.

The output looks like this (invented here):

```
[00:00:03] Speaker 1: so we agree on the second option
[00:00:05] Speaker 2: wait not quite
[00:00:06] Speaker 1: except for the colour
```

WAV, MP3, M4A and the other formats macOS reads are converted with its own
`afconvert`. For the rest (WebM, for one), install `ffmpeg`.

| Option              | What it does                                                         |
| ------------------- | -------------------------------------------------------------------- |
| `--json`            | JSON: segments with their speaker, and each word with its start and end |
| `--srt`             | subtitles                                                            |
| `--language fr`     | sets the language; without it, it is detected once for the recording, and can be wrong on a clip of a few seconds |
| `--model q8`        | the larger weights (1.66 GB instead of 1.08 GB)                      |
| `--turns file.rttm` | your own speaker turns, instead of the ones found here               |

The result goes to standard output: `./dicow audio.wav --srt > audio.srt`.

### Your own speaker turns

If you already know who speaks when, give it as an RTTM file, the format most
diarization tools write. One line is one turn:

```
SPEAKER meeting 1 0.50 4.20 <NA> <NA> Alice <NA> <NA>
SPEAKER meeting 1 3.90 2.10 <NA> <NA> Bob <NA> <NA>
SPEAKER meeting 1 6.40 1.00 <NA> <NA> Alice <NA> <NA>
```

The fields that matter are the recording's name (2nd), the start in seconds
(4th), the duration in seconds (5th) and the speaker (8th). Here Bob starts
while Alice is still talking. The names come back in the output. If the file
covers several recordings, the lines named after your audio file are used.

## Measurements

All of these were made by [Sondine](https://github.com/Synapsr/sondine), where this
port comes from, on an Apple M2 with 16 GB unless said otherwise. This repository's
own command has not been scored on a corpus.

### French meetings

The 8 test meetings of
[SUMM-RE](https://huggingface.co/datasets/linagora/SUMM-RE): French, 2 h 38 min,
31,704 reference words, 3 or 4 speakers, close microphones summed into one track,
with the same diarizer as here. It found the right number of speakers in all 8.

| Weights        | tcpWER  | cpWER   | WER     | Speed           | Memory  |
| -------------- | ------- | ------- | ------- | --------------- | ------- |
| Q8_0           | 17.29 % | 17.10 % | 20.99 % | 3.15× real time | 2.75 GB |
| Q5_0 (default) | 17.55 % | 17.35 % | 21.27 % | 2.59× real time | 2.19 GB |

- tcpWER counts a word as wrong if it is misheard, given to the wrong speaker, or
  placed more than 5 seconds off.
- The error rates are those of the worker at Sondine's commit `33bf374f`. The
  meetings were not scored again after the two changes that followed: one made it
  faster, the other chooses the language more carefully. All 8 still come out in
  French.
- Speed is older: it comes from Sondine's benchmark tool, before the repair of
  looping windows and before the present worker, which takes about 30 % less time.
  The eight meetings were not timed again. Another job slowed the end of the Q5_0
  run; it ran at 3.00× on the six meetings before that.
- Memory is what the Mac really sets aside while DiCoW decodes: the rise of the
  system's wired pages, on two minutes of an AMI meeting with four speakers. A longer
  recording takes more, by an estimated 0.85 GB per hour.
- Each speaker is a separate pass, so more speakers take longer.
- Half of the words are timed within 30 ms of the reference.
- With unquantized weights, one of these meetings scores the same as the original
  PyTorch model: 10.51 % tcpWER.

### English meetings

Four test meetings of AMI (EN2002a, ES2004a, IS1009a, TS3003a), 1 h 32 min,
headset microphones mixed into one track, Q5_0, language detected, with the worker
in this repository. **DiCoW was trained on AMI's training part, so this checks the
port, not how DiCoW does on English meetings it has never met.**

| Contractions  | tcpWER  | cpWER   |
| ------------- | ------- | ------- |
| counted alike | 17.46 % | 17.04 % |
| as written    | 30.49 % | 29.99 % |

DiCoW writes "it is" where AMI's reference has "it's": the first line counts them
as the same words, the second as errors. Of the words said alone, 91 % are found;
of those said over someone else, 74 %.

### One person reading

Forty readings of about two minutes from Multilingual LibriSpeech's test part, ten
readers per language, Q5_0, language detected, with the worker in this repository.
The diarizer found one speaker in each.

| Language | Words | WER     |
| -------- | ----- | ------- |
| Spanish  | 3,251 | 3.66 %  |
| French   | 3,537 | 5.48 %  |
| German   | 3,054 | 6.02 %  |
| Italian  | 2,707 | 11.23 % |

Ten readers is few: in Italian they range from 3.5 % to 21.1 %. The books are old,
and their spelling counts as errors.

### This command, timed

On an M5 with 32 GB running on battery, a 17 min 29 s meeting with 4 speakers (AMI
ES2004a, English) took 2 min 37 s from start to finish with Q5_0, or 6.7× real
time. That was a single run, before the faster worker.

## Limits

- **One language per recording.** Without `--language`, it is chosen on up to three
  separate windows of 30 seconds, those with the most speech; a recording under a
  minute has one. If the choice is wrong, the whole text comes out translated. If
  you know the language, give it. How often it is right was measured by applying
  the worker's rule to the model's own probabilities, read with a separate tool:
  - _From one minute up:_ right on all 461 recordings and excerpts tried (meetings
    in French and English, readings in French, German, Spanish and Italian).
  - _Short clips:_ outside English, 20 of 144 clips of 1 or 2 seconds were given
    the wrong language, and 11 of 320 readings of 3 or 5 seconds, all German or
    Italian. One of 160 readings of 30 seconds was wrong too. English was never
    missed, on 458 clips.
  - _Two languages:_ everything is written in one of them. On French and English
    sentences put together, 5 minutes each, the main language was chosen in 90 of
    96. The 6 misses were all among the 16 that were 65 % English, and came out in
    French.
  - Over 55 minutes, the language is the one of the first part.
- **It depends on the speaker turns.** A voice the diarizer misses is not
  transcribed, and two voices it merges come out as one.
- **Meetings were measured in French and English only,** and the English ones come
  from a corpus DiCoW was trained on, as does the demo. German, Spanish and Italian
  were measured on one person reading aloud, not on conversations.
- On the AMI meeting tried here, DiCoW writes in lower case, without
  punctuation, and spells contractions out ("it is").
- **Tried on macOS with Apple silicon only.** Linux has not been tried. The
  diarizer downloaded here is a Mac program, so `--turns` would be required there.
- At most 64 speakers. Recordings over 55 minutes are cut in a silence and
  transcribed in parts.

## How it is made

`dicow` is a Python script with no dependency. It prepares the audio, runs the
diarizer, then drives a C++ worker. That worker and the whisper.cpp patch are in
`sondine/`, copied unchanged from the Sondine commit written in `sondine/COMMIT`.
To take a newer one:

```bash
scripts/sync-from-sondine.sh ../sondine <commit>
scripts/sync-from-sondine.sh --check ../sondine
```

`python3 tests/test_dicow.py` needs no model and no network. `python3
tests/full.py` runs the demo for real and checks the result.

## Credits and licenses

DiCoW, its training and its evaluation are the work of BUT Speech@FIT. If you use
it, cite their papers:

```bibtex
@article{polok2026sedicow,
  title={SE-DiCoW: Self-Enrolled Diarization-Conditioned Whisper},
  author={Alexander Polok and Dominik Klement and Samuele Cornell and Matthew Wiesner and Jan Černocký and Sanjeev Khudanpur and Lukáš Burget},
  journal={arXiv preprint arXiv:2601.19194},
  year={2026}
}

@article{POLOK2026101841,
  title = {DiCoW: Diarization-conditioned Whisper for target speaker automatic speech recognition},
  journal = {Computer Speech & Language},
  volume = {95},
  year = {2026},
  doi = {10.1016/j.csl.2025.101841},
  author = {Alexander Polok et al.}
}

@inproceedings{10887683,
  title={Target Speaker ASR with Whisper},
  author={Polok, Alexander et al.},
  booktitle={ICASSP 2025},
  year={2025},
  doi={10.1109/ICASSP49660.2025.10887683}
}
```

| What                                                                                       | Whose                           | License     |
| ------------------------------------------------------------------------------------------ | ------------------------------- | ----------- |
| This repository, patch included                                                            | Téo Goulois                     | MIT         |
| [DiCoW v3.3 large](https://huggingface.co/BUT-FIT/DiCoW_v3_3_large), [converted to GGML](https://huggingface.co/Synapsr/dicow-v3.3-large-ggml) | BUT Speech@FIT | CC-BY-4.0 |
| [whisper.cpp](https://github.com/ggml-org/whisper.cpp) and ggml                            | the ggml authors                | MIT         |
| [speech.cpp](https://github.com/nyosegawa/speech.cpp), which runs the diarizer             | its authors                     | MIT         |
| [Nemotron-3-Diarization 99M](https://huggingface.co/nvidia/Nemotron-3-Diarization), [as GGUF](https://huggingface.co/sakasegawa/Nemotron-3-Diarization-GGUF) | NVIDIA | OpenMDW-1.1 |
| The demo, 30 s of [AMI](https://groups.inf.ed.ac.uk/ami/corpus/) ES2004a                   | the AMI consortium              | CC-BY-4.0   |

More in [NOTICE](NOTICE).
