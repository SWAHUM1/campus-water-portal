interface PaginationProps {
  page: number;
  pages: number;
  total: number;
  onPageChange: (page: number) => void;
}

export function Pagination({ page, pages, total, onPageChange }: PaginationProps) {
  return (
    <nav className="pagination" aria-label="Pagination">
      <span>
        Page {page} of {Math.max(pages, 1)} · {total} record{total === 1 ? "" : "s"}
      </span>
      <div className="pagination-actions">
        <button
          className="button button-secondary button-small"
          type="button"
          disabled={page <= 1}
          onClick={() => onPageChange(page - 1)}
        >
          Previous
        </button>
        <button
          className="button button-secondary button-small"
          type="button"
          disabled={page >= pages}
          onClick={() => onPageChange(page + 1)}
        >
          Next
        </button>
      </div>
    </nav>
  );
}
