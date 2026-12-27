import type { BoardPlayer } from "@/lib/types";
import { StatusBadge } from "./StatusBadge";

export function Board({ players, myId }: { players: BoardPlayer[]; myId: string }) {
  const out = players.filter((player) => player.disqualified).length;
  return (
    <>
      <p className="board-count">
        {players.length === 1 ? "שחקן אחד" : `${players.length} שחקנים`}
        {out > 0 && `, ${out === 1 ? "אחד פסול" : `${out} פסולים`}`}
      </p>
      <table className="board">
        <thead>
          <tr>
            <th scope="col">שם מלא</th>
            <th scope="col">המילה האסורה</th>
            <th scope="col">סטטוס</th>
          </tr>
        </thead>
        <tbody>
          {players.map((player) => (
            <tr key={player.id} className={player.disqualified ? "is-out" : undefined}>
              <th scope="row">
                <bdi>{player.name}</bdi>
                {player.id === myId && <span className="board-me"> (השם שלך)</span>}
              </th>
              <td>
                {player.word ? (
                  <bdi className="board-word">{player.word}</bdi>
                ) : (
                  <span className="board-empty">{player.revealing ? "המילה בהגרלה עכשיו" : "עוד אין מילה"}</span>
                )}
              </td>
              <td>
                <StatusBadge out={player.disqualified} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {players.length === 1 && <p className="board-hint">שחקנים נוספים יופיעו כאן ברגע שיירשמו.</p>}
    </>
  );
}
