import { MongoClient, type Db } from "mongodb";

export interface ProfileDoc {
  _id: string;
  name: string;
  role: string;
  email: string;
  github: string;
  linkedin: string;
  about_md: string;
}

export interface ProjectDoc {
  title: string;
  description: string;
  url: string;
  image: string;
  order: number;
}

export interface PostDoc {
  slug: string;
  title: string;
  date: string;
  description: string;
  content: string;
  published?: boolean;
}

/**
 * Ensures unencoded special characters (such as #, %, ^) in the URI password
 * do not break the MongoDB connection string parser.
 */
export function normalizeMongoUri(rawUri: string): string {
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

  if (!hasInvalidPercent && !hasUnsafeChars) {
    return rawUri;
  }

  return `${rawUri.slice(0, schemeEnd + 3)}${encodeURIComponent(decodeSafe(user))}:${encodeURIComponent(pass)}@${hostAndRest}`;
}

function decodeSafe(value: string): string {
  try {
    return decodeURIComponent(value);
  } catch {
    return value;
  }
}

const DB_NAME = process.env.MONGODB_DB || import.meta.env.MONGODB_DB || "mi_portafolio";

const globalForMongo = globalThis as typeof globalThis & {
  __mongoClientPromise?: Promise<MongoClient>;
};

export async function getDb(): Promise<Db> {
  const rawUri = process.env.MONGODB_URI || import.meta.env.MONGODB_URI;
  if (!rawUri) {
    throw new Error("MONGODB_URI no está definida en las variables de entorno.");
  }

  if (!globalForMongo.__mongoClientPromise) {
    const uri = normalizeMongoUri(rawUri);
    const client = new MongoClient(uri, {
      maxPoolSize: 5,
      serverSelectionTimeoutMS: 8000,
    });
    globalForMongo.__mongoClientPromise = client.connect();
  }

  const client = await globalForMongo.__mongoClientPromise;
  return client.db(DB_NAME);
}

const DEFAULT_PROFILE: ProfileDoc = {
  _id: "main",
  name: "Name",
  role: "Role",
  email: "",
  github: "",
  linkedin: "",
  about_md: "about.md no encontrado",
};

export async function getProfile(): Promise<ProfileDoc> {
  const db = await getDb();
  const doc = await db.collection<ProfileDoc>("profile").findOne({ _id: "main" });
  return doc ?? DEFAULT_PROFILE;
}

export async function getProjects(): Promise<ProjectDoc[]> {
  const db = await getDb();
  return db
    .collection<ProjectDoc>("projects")
    .find({})
    .sort({ order: 1, title: 1 })
    .toArray();
}

export async function getPosts(): Promise<PostDoc[]> {
  const db = await getDb();
  return db
    .collection<PostDoc>("posts")
    .find({ published: { $ne: false } })
    .sort({ date: -1 })
    .toArray();
}

export async function getPostBySlug(slug: string): Promise<PostDoc | null> {
  const db = await getDb();
  return db
    .collection<PostDoc>("posts")
    .findOne({ slug, published: { $ne: false } });
}
