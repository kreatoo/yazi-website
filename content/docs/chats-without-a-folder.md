# Chats without a folder

A chat without a folder is only the agent. It has no project and no access to the files on your
computer. It can think, search the web, run Python and use the MCP servers you have set up.

## Start one

- **Web and yazi Lite:** open the folder menu of a new chat and pick **No folder**.
- **Terminal:** `/chat` in yazi, or `yazi chat` in the shell.

```text
/chat                       an empty chat
/chat what is a monad?      the same, and the text is sent as the first message
```

```sh
yazi chat "plan my week"    opens yazi on a new chat, with the text in the input box
```

The choice is for that one chat. The folder you used last stays the default. The chats stand together
under **Chats**, above your folders.

## What the agent can and cannot do

It can search the web, run Python, use skills that need no project and your MCP servers, and start
subagents and heartbeats, which keep the same limits.

It cannot read, list or change a file on your computer, in a project or in another chat. Requests for
files, SSH, devices, computer use or commands on your computer are refused at once, without asking you.
It is told that there is no project; no `AGENTS.md`, notes or git state of one are loaded. Notes you keep
for all projects are.

An MCP server you have set up runs on your computer with your rights, as in every chat. If you have one
that reads files, the agent can ask it to.

## Files you attach

Each such chat has a private folder of its own. What you attach goes there, and so does what the agent
makes; pictures from it can be shown in an answer. Another chat cannot see it. A copy of the chat gets a
copy of the folder. Deleting the chat deletes it, and the Storage page counts it.

## Limits

- The sandbox is always on, with no file access, and cannot be changed: start a new chat in a folder when
  the agent needs files.
- It needs a working sandbox. Without one the choice is missing, and yazi refuses such a chat.
- It runs on the computer yazi runs on, not on another machine, and not with an ACP agent such as
  Claude Code, which works outside the sandbox. A subagent of such a chat never takes an ACP agent either.
- The only permissions it may ask for are the network rules: `network.url` and `network.listen`. Any
  other name is refused, however it is spelled, and so is Computer Use.
- It does not read the Homebrew and `/usr/local` configuration folders (`etc` and `var`).
- The pictures and attachments you send go to the chat's own `.yazi/uploads`; the page gets the name
  inside that folder, not the folder's full path.
- A chat's folder is recognised by its place and name (`chats/<session id>`), so the chat keeps its limits
  when the state directory moves. At start, a row that names a folder under the old place is pointed at
  the folder under the new one.

Code: `internal/app/chat_no_folder.go` (`folderless` is the one test for such a chat) and
`Specification.PrivateWork` in `internal/sandbox`. Tests: `internal/app/chat_no_folder*_test.go` and the
`files/private-work` case in `internal/sandbox/contracttest`. The folders are `chats/<session id>` in the
state directory; one that no chat names is removed at start when it is empty or its chat was deleted, else
after 30 days without a change. A folder named by a session that exists is always kept.
