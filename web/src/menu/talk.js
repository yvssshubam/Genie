import { DefaultChatTransport, readUIMessageStream } from 'ai'

// Sends one message to Twiggy and reads the answer while it is being written. Only this file uses
// the AI library, so the browser loads it for the chat and not for the first page.
//
// onMessage gets the answer so far. The promise ends when the answer is saved on the server.
export async function talk({ conversationId, text, how, onMessage }) {
  const transport = new DefaultChatTransport({
    api: '/api/chat',
    // Only the newest message is sent. The server has the others.
    prepareSendMessagesRequest: () => ({ body: { conversation_id: conversationId, text, how } }),
  })
  const stream = await transport.sendMessages({
    trigger: 'submit-message',
    chatId: conversationId,
    messages: [{ id: 'new', role: 'user', parts: [{ type: 'text', text }] }],
  })
  for await (const message of readUIMessageStream({ stream, terminateOnError: true })) onMessage(message)
}
