/**
 * Reads the chat reply. Each event is `data: {json}` followed by a blank line;
 * the event types are listed in routes/chat.py.
 *
 * Network reads can end anywhere, even inside a character or a line, so text is
 * kept in a buffer until a whole line has arrived.
 */
function createChatStreamParser(onEvent) {
    const decoder = new TextDecoder();
    let buffer = '';
    let finished = false;

    function readLine(line) {
        if (finished || !line.startsWith('data:')) return;
        let event;
        try {
            event = JSON.parse(line.slice(5));
        } catch {
            onEvent({ type: 'incomplete', message: 'Part of this answer could not be read.' });
            return;
        }
        if (event.type === 'done') finished = true;
        else onEvent(event);
    }

    return {
        push(bytes) {
            buffer += decoder.decode(bytes, { stream: true });
            const lines = buffer.split(/\r?\n/);
            buffer = lines.pop();
            lines.forEach(readLine);
        },
        /** Call when the connection closes. */
        end() {
            buffer += decoder.decode();
            if (buffer) readLine(buffer);
            buffer = '';
            if (!finished) {
                onEvent({ type: 'incomplete', message: 'The connection closed before the answer was finished.' });
            }
        },
    };
}

if (typeof module !== 'undefined') module.exports = { createChatStreamParser };
