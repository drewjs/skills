type Dict<T> = { [K in keyof T]: T[K] extends infer U ? U : never };

export function pick<T extends Dict<Record<string, string>>>(
  input: T,
  keys: Array<keyof T>,
): string {
  const parts = keys.map((key) => {
    const value = input[key];
    return `${String(key)}=${typeof value === "string" ? value : `nested ${ `{${String(key)}}` }`}`;
  });
  return `picked ${ parts.join(",") }`;
}

export const slash = 8 / 2 / 1;
export const re = /foo\/bar\/\/baz/;
