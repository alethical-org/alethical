// Vercel serves existing files before rewrites. A missing script must not
// inherit the year-long browser lifetime of a successful release asset.
type MissingResponse = {
  setHeader(name: string, value: string): void;
  status(code: number): MissingResponse;
  end(): void;
};

export default function missingRelease(_request: unknown, response: MissingResponse) {
  response.setHeader("Cache-Control", "no-store");
  response.status(404).end();
}
