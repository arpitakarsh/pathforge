import { createApp } from './app';
import { healthCheck } from './db';

const PORT = Number(process.env.PORT) || 3000;

async function main() {
  await healthCheck();
  const app = createApp();
  app.listen(PORT, () => {
    console.log(`Knowledge store API listening on port ${PORT}`);
  });
}

main().catch((err) => {
  console.error('Failed to start knowledge store:', err);
  process.exit(1);
});
