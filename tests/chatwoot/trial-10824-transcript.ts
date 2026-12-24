// M0 trial, not a regression test: does an emailed transcript show the agent's
// private sign-in address? https://github.com/chatwoot/chatwoot/issues/10824
// Usage: node --env-file=.env tests/chatwoot/trial-10824-transcript.ts
// Exit code: 0 = address not shown, 1 = address shown, 2 = the check could not run.
import { randomUUID } from 'node:crypto';

const app = 'http://localhost:3000';
const mail = 'http://localhost:8025/api/v1';
const agent = 'agent.a.private@staff.example.test';
const customer = 'customer.a@customers.example.test';

type Headers = Record<string, string>;
type Email = { ID: string; Subject: string; From: { Name: string; Address: string }; HTML: string; Text: string };

async function request(url: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(url, init);
  if (!response.ok) throw new Error(`${init?.method ?? 'GET'} ${url} returned ${response.status}`);
  return response;
}

async function waitForEmail(recipient: string, text: string): Promise<Email> {
  const deadline = Date.now() + 60_000;
  while (Date.now() < deadline) {
    const query = encodeURIComponent(`to:"${recipient}"`);
    const found = (await (await request(`${mail}/search?query=${query}`)).json()) as { messages: { ID: string }[] };
    for (const { ID } of found.messages) {
      const email = (await (await request(`${mail}/message/${ID}`)).json()) as Email;
      if (`${email.HTML}${email.Text}`.includes(text)) return email;
    }
    await new Promise((resolve) => setTimeout(resolve, 1000));
  }
  throw new Error(`No email to ${recipient} containing the agent reply arrived within 60 s`);
}

async function main(): Promise<boolean> {
  const password = process.env['SEED_USER_PASSWORD'];
  if (!password) throw new Error('SEED_USER_PASSWORD is not set');

  const { version } = (await (await request(`${app}/api`)).json()) as { version: string };
  const signIn = await request(`${app}/auth/sign_in`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ email: agent, password }),
  });
  const { data: user } = (await signIn.json()) as { data: { account_id: number } };
  const headers: Headers = { 'content-type': 'application/json' };
  for (const name of ['access-token', 'client', 'uid', 'token-type']) headers[name] = signIn.headers.get(name) ?? '';

  const conversations = `${app}/api/v1/accounts/${user.account_id}/conversations`;
  const list = (await (await request(`${conversations}?status=all`, { headers })).json()) as {
    data: { payload: { id: number }[] };
  };
  const id = list.data.payload[0]?.id;
  if (id === undefined) throw new Error('The seeded conversation was not found');

  const reply = `Synthetic agent reply ${randomUUID()}`;
  await request(`${conversations}/${id}/messages`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ content: reply, message_type: 'outgoing', private: false }),
  });
  const replyEmail = await waitForEmail(customer, reply);

  // A separate recipient keeps the transcript apart from the normal reply email.
  const recipient = `transcript-${randomUUID()}@customers.example.test`;
  await request(`${conversations}/${id}/transcript`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ email: recipient }),
  });
  const transcript = await waitForEmail(recipient, reply);

  const shown = [transcript.HTML, transcript.Text].some((part) => part.includes(agent));
  console.log(`Chatwoot version: ${version}`);
  console.log(`Normal reply sent from: ${replyEmail.From.Name} <${replyEmail.From.Address}>`);
  console.log(`Transcript subject: ${transcript.Subject}`);
  for (const line of transcript.HTML.match(/From: [^\n]*?(?=<\/div>)/g) ?? []) console.log(`Transcript line: ${line}`);
  console.log(`Private agent address in transcript: ${shown ? 'YES' : 'no'}`);
  return shown;
}

try {
  process.exitCode = (await main()) ? 1 : 0;
} catch (error) {
  console.error(`Check could not run: ${(error as Error).message}`);
  process.exitCode = 2;
}
