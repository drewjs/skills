type Props = { title: string; items: string[] };

export function View(props: Props) {
  const note = "// not a comment";
  return (
    <section data-note={note}>
      <h1>{props.title}</h1>
      <p>JSX text with // not a comment and /* not a comment */</p>
      {props.items.map((item) => (
        <span key={item}>{`item ${ `{${item}}` }`}</span>
      ))}
    </section>
  );
}
