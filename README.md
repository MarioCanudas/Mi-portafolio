# My Portfolio

Personal portfolio and blog built with **Astro** (SSR), **MongoDB Atlas**, and configured for **AWS Amplify Hosting**.

## Stack

- **Astro** (`output: "server"` with `astro-aws-amplify`)
- **MongoDB** (`mi_portafolio` database with `profile`, `projects`, and `posts` collections)
- **Tailwind CSS v4** + **Radix Colors** (`slate` light/dark theme)
- **Geist Mono** typography

## Local Development

1. Install dependencies:
   ```sh
   npm install
   ```
2. Configure `.env` (see `.env.example`):
   ```env
   MONGODB_URI="mongodb+srv://<usuario>:<password>@cluster0.a2wiyp6.mongodb.net/"
   MONGODB_DB="mi_portafolio"
   ```
3. (Optional) Seed initial data into MongoDB:
   ```sh
   npm run seed
   ```
4. Start dev server:
   ```sh
   npm run dev
   ```

## Deploying to AWS Amplify

1. Connect this repository in the **AWS Amplify Console** (Amplify will detect `amplify.yml`).
2. Add the following **Environment Variables** in Amplify Hosting:
   - `_CUSTOM_IMAGE`: `amplify:al2023` (required for Node.js 22+)
   - `MONGODB_URI`: your MongoDB Atlas connection string
   - `MONGODB_DB`: `mi_portafolio` *(optional, defaults to `mi_portafolio`)*
3. Deploy — `amplify.yml` builds the SSR bundle into `.amplify-hosting` and injects the MongoDB environment variables into `.amplify-hosting/compute/default/.env`.
