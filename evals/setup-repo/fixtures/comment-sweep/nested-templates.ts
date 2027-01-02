type Row = { id: string; label: string };

export function render(rows: Row[], flag: boolean): string {
  const body = rows
    .map((row) => {
      const inner = `id=${row.id} ${ `{${row.label}}` }`;
      return `row:${inner} ${flag ? `on ${ `{${row.id}}` }` : "off"}`;
    })
    .join("|");
  return `outer ${ `mid ${ `deep ${body}` }` }`;
}

export const pattern = /["'`]|\/\/|\/\*/g;
export const quoted = "this string has // not a comment and /* also not */";
