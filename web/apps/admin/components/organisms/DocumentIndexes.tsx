// 문서 하나의 화면에서 그 문서가 든 지식베이스가 둘 이상일 때 보이는 두 부품(group-kb 티켓 06, 그려 둔 보드 doc-view). 하나는 머리의
// 지식베이스 칸에 서는 "지식베이스마다의 색인 상태" 줄들이고(`DocumentIndexLines`), 하나는 조각 목록 위에 서서 조각을 읽을
// 지식베이스를 고르는 칸이다(`ChunkKnowledgeBasePicker`). 지식베이스마다 청킹이 달라 같은 문서라도 조각이 다르다. 둘 다 서버 요청을
// 모른다. 버전 번호는 문서의 `indexes` 에 없어 지식베이스 목록에서 읽은 값을 받는다(`versions`).
import type { DocumentRow } from "../../api/documents";
import type {
  DocumentIndex,
  IndexedKnowledgeBase,
  KnowledgeBaseVersions,
} from "../../format/documents";
import { chunkPickerLabel, indexStatusText } from "../../format/documents";
import { SelectField } from "../molecules/SelectField";

interface DocumentIndexLinesProps {
  readonly indexes: readonly DocumentIndex[];
  /** 지식베이스 UUID 마다의 버전 번호. 지식베이스 목록을 아직 읽지 못했으면 null 이고, 그동안 번호 없이 쓴다. */
  readonly versions: ReadonlyMap<string, KnowledgeBaseVersions> | null;
  /** 문서의 처리 상태. 파일을 읽지 못한 문서(`failed`)는 색인하는 중이 아니므로 남은 조각으로 검색되는지를 쓴다. */
  readonly documentStatus: DocumentRow["status"];
}

function versionNumberOf(
  index: DocumentIndex,
  versions: ReadonlyMap<string, KnowledgeBaseVersions> | null,
): number | null {
  const known = versions?.get(index.knowledge_base_id);
  if (known === undefined) {
    return null;
  }
  return index.index_version === "building" ? known.building : known.current;
}

/** 지식베이스마다 한 줄씩. 이름 다음에 현재 버전과 만드는 중인 버전의 상태를 쓴다. 이름은 글자로만 그린다. */
export function DocumentIndexLines({ indexes, versions, documentStatus }: DocumentIndexLinesProps) {
  return (
    <ul className="flex flex-col gap-1">
      {indexes.map((index) => (
        <li key={`${index.knowledge_base_id}-${index.index_version}`} className="wrap-anywhere">
          <span className="font-mono text-mono">{index.knowledge_base}</span>{" "}
          {indexStatusText(index, versionNumberOf(index, versions), documentStatus)}
        </li>
      ))}
    </ul>
  );
}

interface ChunkKnowledgeBasePickerProps {
  readonly knowledgeBases: readonly IndexedKnowledgeBase[];
  /** 고른 지식베이스의 UUID. */
  readonly value: string;
  readonly onChange: (id: string) => void;
}

/** 조각을 읽을 지식베이스를 고르는 칸. 선택지마다 그 지식베이스의 조각 수를 붙인다. */
export function ChunkKnowledgeBasePicker({
  knowledgeBases,
  value,
  onChange,
}: ChunkKnowledgeBasePickerProps) {
  return (
    <SelectField
      label="지식베이스"
      value={value}
      options={knowledgeBases.map((knowledgeBase) => ({
        value: knowledgeBase.id,
        label: chunkPickerLabel(knowledgeBase),
      }))}
      help="지식베이스마다 청킹이 달라 조각이 다릅니다."
      onChange={onChange}
    />
  );
}
