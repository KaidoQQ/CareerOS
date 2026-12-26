import { tr } from "./locale";
import { useState } from "react";

export const defaults = { query: "", status: "", days: "", scope: "matches" };
const firstPage = { offset: 0, cursors: {} };

// Keep drafts and cursor chains local to the profile that created them.
export function useWorkspace(owner, initial) {
  const [workspaces, setWorkspaces] = useState(() => initial ? { [owner]: initial } : {});
  const { selected = null, edit = null, filters = defaults, offset = 0, cursors = {} } = workspaces[owner] || {};

  function updateWorkspace(changes) {
    setWorkspaces(previous => ({ ...previous, [owner]: { ...previous[owner], ...changes } }));
  }

  function setOffset(value, token, current) {
    updateWorkspace({
      offset: value,
      cursors: token ? { ...cursors, [offset]: current, [value]: token } : cursors,
    });
  }

  function choose(id) {
    if (selected === id) return true;
    if (edit && !window.confirm(tr("Не сохранять изменения письма?"))) return false;
    updateWorkspace({ selected: id, edit: null });
    return true;
  }

  return {
    selected, choose, edit, filters, offset, setOffset,
    cursor: cursors[offset],
    restore: (id, value) => setWorkspaces(previous => ({
      ...previous, [id]: { ...firstPage, filters:value.filters, selected:value.selected, edit:value.edit },
    })),
    resetPage: () => updateWorkspace(firstPage),
    setFilters: value => updateWorkspace({ filters: value, ...firstPage }),
    setEdit: value => updateWorkspace({ edit: value }),
  };
}
