import fs from "node:fs";
import path from "node:path";
import { MongoClient } from "mongodb";

const FALLBACK_PROFILE = {
  _id: "main",
  name: "Mario C.",
  role: "actuary & data dev",
  email: "mario.cz24@outlook.com",
  github: "https://github.com/MarioCanudas",
  linkedin: "https://www.linkedin.com/in/mario-canudas-2943b5345",
  about_md: `# about me
I am an actuary in training with one obsession: building and using tools that are as minimalist as they are powerful. I enjoy combining actuarial rigor with a modern tech stack. I am constantly exploring new tools, but I only adopt those that provide real value and simplicity, filtering out the noise of the purely superficial.

My main driver is continuous learning. More than just a habit, learning has become my primary hobby; there is nothing more rewarding than the technical challenge of mastering a library or solving a complex probability problem.

I don't look for the easiest path, but the most elegant and creative one. I am passionate about tackling challenges from scratch, yet I possess the pragmatism to implement robust, existing solutions when project efficiency demands it.

## core skills
- **languages**: python, sql, r.
- **frameworks**: reflex (frontend), fastapi (backend).
- **data**: pandas, scikit-learn, numpy, tensorflow, traditional actuarial models.
- **tools**: excel, git, docker, linux.`,
};

const FALLBACK_PROJECTS = [
  {
    title: "aether",
    description: "financial analysis platform.",
    url: "https://github.com/larispardo/Aether",
    image: "https://dummyimage.com/600x400/111111/dddddd.png&text=aether",
    order: 1,
  },
  {
    title: "credo",
    description: "api to determine credit card approval using ml.",
    url: "https://github.com/MarioCanudas/Credo",
    image: "https://dummyimage.com/600x400/111111/dddddd.png&text=credo",
    order: 2,
  },
];

const FALLBACK_POSTS = [
  {
    slug: "inicio",
    title: "primera entrada",
    date: "2026-03-28",
    description: "",
    content: `# Bienvenido a mi primer post

Como **Actuary & data dev**, el análisis y el manejo de datos complejas son parte fundamental de mi día. Pero a la hora de presentar información, menos es más.

El diseño de *Theo (t3.gg)* siempre me ha gustado: interfaces limpias, funcionales y sin distracciones. Si visitas su pagina verás que es una copia total a la mia ;)

En este blog estaré compartiendo tanto modelos actuariales de machine learning como reflexiones en general sobre el mundo y nuestra sociedad actual.

## Y si es que te lo preguntase: ¿Por qué Reflex?
Es una gran herramienta para desarrolladores en Python que buscan crear interfaces escalables sin tocar JavaScript o frontend pesado.`,
    published: true,
  },
];

function loadDotEnv(filePath = ".env") {
  if (!fs.existsSync(filePath)) return;
  const lines = fs.readFileSync(filePath, "utf-8").split(/\r?\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eqIdx = trimmed.indexOf("=");
    if (eqIdx === -1) continue;
    const key = trimmed.slice(0, eqIdx).trim();
    let val = trimmed.slice(eqIdx + 1).trim();
    if (
      (val.startsWith('"') && val.endsWith('"')) ||
      (val.startsWith("'") && val.endsWith("'"))
    ) {
      val = val.slice(1, -1);
    }
    if (!(key in process.env)) {
      process.env[key] = val;
    }
  }
}

function normalizeMongoUri(rawUri) {
  const schemeEnd = rawUri.indexOf("://");
  if (schemeEnd === -1) return rawUri;

  const afterScheme = rawUri.slice(schemeEnd + 3);
  const atIdx = afterScheme.lastIndexOf("@");
  if (atIdx === -1) return rawUri;

  const userInfo = afterScheme.slice(0, atIdx);
  const hostAndRest = afterScheme.slice(atIdx + 1);
  const colonIdx = userInfo.indexOf(":");
  if (colonIdx === -1) return rawUri;

  const user = userInfo.slice(0, colonIdx);
  const pass = userInfo.slice(colonIdx + 1);
  const hasInvalidPercent = /%(?![0-9A-Fa-f]{2})/.test(pass);
  const hasUnsafeChars = /[?#/@\s^]/.test(pass);

  if (!hasInvalidPercent && !hasUnsafeChars) return rawUri;

  return `${rawUri.slice(0, schemeEnd + 3)}${encodeURIComponent(user)}:${encodeURIComponent(pass)}@${hostAndRest}`;
}

function parseFrontmatter(raw) {
  const match = raw.match(/^---\r?\n([\s\S]*?)\r?\n---\r?\n?([\s\S]*)$/);
  if (!match) {
    return { data: {}, content: raw.trim() };
  }
  const data = {};
  for (const line of match[1].split(/\r?\n/)) {
    const colon = line.indexOf(":");
    if (colon === -1) continue;
    const key = line.slice(0, colon).trim();
    let value = line.slice(colon + 1).trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    data[key] = value;
  }
  return { data, content: match[2].trim() };
}

function loadSeedData() {
  if (!fs.existsSync("content.json")) {
    return {
      profile: FALLBACK_PROFILE,
      projects: FALLBACK_PROJECTS,
      posts: FALLBACK_POSTS,
    };
  }

  const contentJson = JSON.parse(fs.readFileSync("content.json", "utf-8"));
  const aboutMd = fs.existsSync("about.md")
    ? fs.readFileSync("about.md", "utf-8")
    : FALLBACK_PROFILE.about_md;

  const profile = {
    _id: "main",
    name: contentJson.name || FALLBACK_PROFILE.name,
    role: contentJson.role || FALLBACK_PROFILE.role,
    email: contentJson.email || "",
    github: contentJson.github || "",
    linkedin: contentJson.linkedin || "",
    about_md: aboutMd,
  };

  const projects = (Array.isArray(contentJson.projects)
    ? contentJson.projects
    : FALLBACK_PROJECTS
  ).map((p, idx) => ({
    title: p.title,
    description: p.description || "",
    url: p.url || "",
    image: p.image || "",
    order: idx + 1,
  }));

  const posts = [];
  if (fs.existsSync("blog_posts")) {
    for (const file of fs.readdirSync("blog_posts")) {
      if (!file.endsWith(".md")) continue;
      const slug = file.replace(/\.md$/, "");
      const raw = fs.readFileSync(path.join("blog_posts", file), "utf-8");
      const { data, content } = parseFrontmatter(raw);
      posts.push({
        slug,
        title: data.title || slug,
        date: data.date ? String(data.date) : "",
        description: data.description || "",
        content,
        published: true,
      });
    }
  }

  return {
    profile,
    projects,
    posts: posts.length > 0 ? posts : FALLBACK_POSTS,
  };
}

async function seed() {
  loadDotEnv();
  const rawUri = process.env.MONGODB_URI;
  if (!rawUri) {
    throw new Error("MONGODB_URI no está definida en .env");
  }
  const dbName = process.env.MONGODB_DB || "mi_portafolio";
  const { profile, projects, posts } = loadSeedData();

  const client = new MongoClient(normalizeMongoUri(rawUri), {
    serverSelectionTimeoutMS: 10000,
  });

  try {
    await client.connect();
    const db = client.db(dbName);

    await db
      .collection("profile")
      .replaceOne({ _id: "main" }, profile, { upsert: true });
    console.log("Seeded profile collection (1 document).");

    for (const p of projects) {
      await db
        .collection("projects")
        .replaceOne({ title: p.title }, p, { upsert: true });
    }
    console.log(`Seeded projects collection (${projects.length} documents).`);

    for (const post of posts) {
      await db
        .collection("posts")
        .replaceOne({ slug: post.slug }, post, { upsert: true });
    }
    try {
      await db.collection("posts").createIndex({ slug: 1 }, { unique: true });
    } catch (err) {
      console.warn("Could not ensure unique index on posts.slug:", err.message);
    }
    console.log(`Seeded posts collection (${posts.length} documents).`);
  } finally {
    await client.close();
  }
}

seed().catch((err) => {
  console.error("Seed failed:", err);
  process.exit(1);
});
