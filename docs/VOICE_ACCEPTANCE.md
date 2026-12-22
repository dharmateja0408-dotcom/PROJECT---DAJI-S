# Conversational voice acceptance

## Implementation and limits

Voice Companion starts microphone capture only after creating an authenticated,
user-owned assistant conversation. The browser requests echo cancellation,
noise suppression and automatic gain control. Web Audio measures microphone
energy and uses a noise threshold, a 300 ms sustained onset for interruption,
and an 850 ms pause to submit finalized text. Interim-only text waits 1600 ms
for a final result before submission. Browser SpeechRecognition
provides interim and final text and is restarted after normal termination.
The browser may send audio to its speech service. DAJIS does not receive or
store raw microphone audio. Check the browser vendor's privacy and language
support before use.

The existing authenticated assistant endpoint family streams NDJSON text over
HTTPS (or localhost HTTP). The configured local Ollama model streams structured
JSON. Complete answer prefixes are delivered incrementally and the final
response is validated before saving. Deterministic sales answers can arrive
as one chunk. Text is previewed as it arrives. Browser speech synthesis queues
sentence-sized chunks after the complete response is validated and saved.
This avoids speaking malformed or incomplete output. Text and completed answers are stored in the user's existing assistant
conversation. Legacy voice history is restricted to its creator.

Interruption aborts the response request, clears queued speech and cancels
playback. Closing the HTTP stream closes the upstream Ollama request; the
provider may take a short time to stop computation. Browser recognition and
microphone capture remain active while speech plays. Echo cancellation and
speech recognition use browser/device implementations and may not share the
same audio processing path. Acoustic echo can cause false interruptions or
missed speech. This is not a server-side audio transport or a guarantee of
full-duplex operation on every device. No extra model or voice service is
installed. Browsers without recognition, Web Audio, or synthesis use text mode.

Session authorization is checked on start, every response, and every 30 seconds
while active. Loss of authorization/connectivity stops capture. Recognition
reconnects with bounded retries. Ending or muting stops recognition and
cancels current output; muting disables the audio track. Ending releases it.

## Manual acceptance

Use a supported browser, a headset first, and HTTPS or localhost. Confirm the
configured local Ollama model is running and the browser has speech support
for the selected language. Repeat on each target browser and device, including
speakers and a noisy environment.

1. Sign in, select a business and open Voice Companion. Select the language.
2. Start once and grant microphone permission. Confirm Listening and mic on.
3. Ask three questions with natural pauses, including a follow-up referring to
   the previous answer. Confirm no repeated button press is needed.
4. Ask a question with a long answer. Observe text appearing during streaming
   and speech beginning after the completed response is validated.
5. Speak over the answer. Confirm playback stops, the new utterance is captured
   and answered, and the previous response does not resume.
6. Repeat with the Interrupt control. Mute and unmute. Confirm no transcription
   while muted. End and verify the browser microphone indicator turns off.
7. Deny permission, unplug the microphone, and interrupt network access.
   Confirm clear errors, retry behavior and working text fallback.
8. Sign out or revoke membership while listening. Confirm capture stops after
   the authorization check. Verify a second user cannot read the conversation.
9. Repeat for English, Telugu and Hindi where the browser supports them.

Headless Chrome testing used a fake microphone and mocked recognition/synthesis
to exercise capture, speech queue, interruption and cleanup. A separate
native Chrome probe observed recognition and synthesis start events overlapping
with a fake microphone and muted output. It did not verify transcription,
audibility or acoustic echo cancellation. Safari WebDriver could not create
a session because remote automation is disabled. Real microphone, browser
speech services, audible playback and simultaneous human speech remain manual
acceptance checks.
