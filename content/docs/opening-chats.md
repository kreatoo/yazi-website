# Opening a chat

What you see while a chat or a subagent's log is being read, and what happens
when the daemon is slow, busy or gone for a moment. It matters most on a slow
disk or network.

## In the terminal

- Picking a chat shows `Opening chat…` in the status line after 150 ms if the
  chat is still not there; a chat that opens normally never flashes it.
- With no answer after 4 seconds it reads
  `Opening chat: no answer yet. Choose a chat to try again.` The read goes on.
  Choosing another chat gives up on this one; choosing the same chat again asks
  for it afresh.
- While the daemon restarts or reports that it is busy, the switch waits and
  tries again by itself, for up to a minute.
- If the chat is opened but its messages cannot be read, you see
  `could not load this chat (...); trying again`. It is read again by itself,
  waiting a little longer each time and at most 10 seconds.
- If the chat cannot be opened at all, the one you were in stays on screen with
  `could not open the chat, choose it again to retry: ...`.
- At start-up the chat is shown as soon as it arrives. The command list,
  providers, account name and endpoint progress follow.

What the chat says while it is being read is kept and added when the read lands.

## In the web chat

- An opened chat shows `loading transcript` until its messages arrive.
- With no answer after 4 seconds it says so and offers **retry**. The page keeps
  trying, and checks that its connection is still alive.
- A message that cannot be drawn is replaced by
  `This message could not be shown (entry ...)`. The rest of the chat stays. The
  browser console has the reason.
- A subagent's log that cannot be read shows the reason and a **Retry** button,
  and is read again by itself.

## While a message is on its way

- In the terminal, pressing Enter in an idle chat paints your message in the
  transcript in the same frame, with `Sending` (or `Starting runtime`) in the
  status line while the daemon has not answered yet. It stays one bubble when
  the daemon's own entry arrives, whether that entry comes before or after the
  send is accepted, and also when the delivery event and the turn it names
  arrive before the send is answered (the event stream may name the turn with
  an id of its own); once accepted, a prompt a plugin rewrote replaces the
  bubble instead of adding a second one.
- If the turn the delivery named ends before the send is accepted, the status
  line does not start running for the answer: the answer can name a turn id of
  its own, and no end is ever reported for that one.
- If the daemon refuses the message or the send fails, the bubble leaves the
  transcript and the text and attached images go back to the message box behind
  anything typed meanwhile; the status line gives the reason.
- A message still on its way stays with the chat you sent it to. Switching to
  another chat hides it there and switching back shows it again; a resync or
  snapshot in between neither doubles nor drops it. Messages from another client
  and queued or steered messages keep their own rows.
- The web chat shows a sent message the same way until its entry arrives; the
  web outbox keeps a queued message only while the daemon still holds it.

## Typing while a chat opens

In the terminal, a message (or slash command) sent while a chat is still opening
waits for the chat that was chosen when Enter was pressed. It is sent only once
that chat is on screen. If another chat opens first, or the chosen chat does not
open, the text goes back to the message box as a draft instead of being sent
elsewhere; a slash command returned that way is not run.

## Older messages

Both the terminal and the web chat read older history ahead of the reader: while
fewer than two screens of what is already held are above them, the next page is
asked for, one page at a time (100 messages in the terminal, 40 in the web chat).
The page is added above without moving the lines on screen.

- **Terminal:** if a page fails, the status line says
  `Could not load older messages: ...` once and loading waits. The next scroll
  up asks again; a page that lands clears the message.
- **Web chat:** a failed page is reported at the top of the chat with **retry**,
  and is not asked for again until retry is pressed or the connection comes
  back. A page with no answer after 15 seconds fails that way.

## Limits

- The 4 second, 10 second and one minute limits are fixed.
- A switch you give up on may still be finished by the daemon; yazi then tells
  it to forget that client's interest in the chat.
