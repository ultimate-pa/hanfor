/**
 * Column resizing for DataTables 2 tables: drag the border between two column headers to move it.
 *
 * DataTables 2 sizes the columns through <colgroup><col> elements and recalculates them whenever the table container
 * changes its size or a column is shown or hidden. This module works with that:
 * - Dragging a border resizes the two columns next to it by the same amount, so the border follows the pointer and the
 *   table keeps its width.
 * - On the first resize, the table switches to `table-layout: fixed`, and every visible column keeps its current width
 *   as a share of the table width. As shares (percentages), the widths scale with the window.
 * - After DataTables recalculated the column widths (event column-sizing), the shares are applied again. When a column
 *   is shown or hidden, the shares are dropped and the automatic widths of DataTables are used again.
 * - Pointer presses on a border are not passed on, so ColReorder does not move the column, and the click at the end of a
 *   drag does not order the table.
 * The widths are not saved: after a page reload, the table starts with the automatic widths. Only left-to-right tables
 * are supported.
 */

// Distance from a border (in px, on both sides) within which a press grabs it.
const HANDLE_HALF_WIDTH = 6
// A column cannot be made narrower than this (in px), which leaves room for the ordering icon.
const MIN_COLUMN_WIDTH = 48

const RESIZABLE_CLASS = 'dt-column-resize'
const RESIZED_CLASS = 'dt-columns-resized'
const HOVER_CLASS = 'dt-column-resize-hover'
const DRAGGING_CLASS = 'dt-column-resizing'

/**
 * @param table DataTables API instance. Call it after ColReorder is set up for the table, if the table uses ColReorder.
 */
function enableColumnResize(table) {
  const tableNode = table.table().node()
  const header = table.table().header()
  // <col> element -> share of the table width. The <col> elements move along when ColReorder reorders the columns.
  const shares = new WeakMap()
  let resized = false
  let drag = null

  tableNode.classList.add(RESIZABLE_CLASS)

  // Both lists contain the visible columns in display order.
  const headerCells = () => Array.from(header.rows[0].cells)
  const colElements = () => Array.from(tableNode.querySelector(':scope > colgroup').children)

  function applyShares() {
    for (const col of colElements()) {
      const share = shares.get(col)
      if (share !== undefined) {
        col.style.width = share * 100 + '%'
      }
    }
  }

  function startResizedLayout() {
    const widths = headerCells().map((cell) => cell.getBoundingClientRect().width)
    const total = widths.reduce((sum, width) => sum + width, 0)
    colElements().forEach((col, i) => shares.set(col, widths[i] / total))
    tableNode.classList.add(RESIZED_CLASS)
    resized = true
    applyShares()
  }

  /**
   * @returns display index of the column to the left of the border at clientX, or -1 if clientX is not on a border of
   *          the given header cell. The outer borders of the first and the last column cannot be dragged.
   */
  function borderAt(cell, clientX) {
    const cells = headerCells()
    const i = cells.indexOf(cell)
    if (i === -1) {
      return -1
    }
    const rect = cell.getBoundingClientRect()
    if (rect.right - clientX < HANDLE_HALF_WIDTH && i < cells.length - 1) {
      return i
    }
    if (clientX - rect.left < HANDLE_HALF_WIDTH && i > 0) {
      return i - 1
    }
    return -1
  }

  function headerCellOf(target) {
    const cell = target.closest('th, td')
    return cell && header.contains(cell) ? cell : null
  }

  function pointOf(event) {
    return event.touches ? event.touches[0] : event
  }

  function onPointerDown(event) {
    if (event.type === 'mousedown' && event.button !== 0) {
      return
    }
    const point = pointOf(event)
    const cell = headerCellOf(event.target)
    const left = cell ? borderAt(cell, point.clientX) : -1
    if (left === -1) {
      return
    }
    // The press belongs to the resize: ColReorder listens on the header cells, so it does not get the event.
    event.stopPropagation()
    // no text selection, no scrolling on touch devices
    event.preventDefault()

    if (!resized) {
      startResizedLayout()
    }
    const cols = colElements()
    drag = {
      startX: point.clientX,
      tableWidth: tableNode.getBoundingClientRect().width,
      leftCol: cols[left],
      rightCol: cols[left + 1],
      leftShare: shares.get(cols[left]),
      rightShare: shares.get(cols[left + 1]),
    }
    document.body.classList.add(DRAGGING_CLASS)
    document.addEventListener('mousemove', onPointerMove)
    document.addEventListener('touchmove', onPointerMove, { passive: false })
    document.addEventListener('mouseup', onPointerUp)
    document.addEventListener('touchend', onPointerUp)
    document.addEventListener('touchcancel', onPointerUp)
  }

  function onPointerMove(event) {
    event.preventDefault()
    const { startX, tableWidth, leftCol, rightCol, leftShare, rightShare } = drag
    const pairWidth = (leftShare + rightShare) * tableWidth
    const wantedLeftWidth = leftShare * tableWidth + pointOf(event).clientX - startX
    const leftWidth = Math.max(MIN_COLUMN_WIDTH, Math.min(wantedLeftWidth, pairWidth - MIN_COLUMN_WIDTH))
    shares.set(leftCol, leftWidth / tableWidth)
    shares.set(rightCol, (pairWidth - leftWidth) / tableWidth)
    applyShares()
  }

  function onPointerUp() {
    document.removeEventListener('mousemove', onPointerMove)
    document.removeEventListener('touchmove', onPointerMove)
    document.removeEventListener('mouseup', onPointerUp)
    document.removeEventListener('touchend', onPointerUp)
    document.removeEventListener('touchcancel', onPointerUp)
    document.body.classList.remove(DRAGGING_CLASS)
    drag = null
    // The click that follows the release would order the table by the column under the pointer. It is dispatched
    // right after the mouseup, before the timeout runs.
    window.addEventListener('click', swallowClick, true)
    setTimeout(() => window.removeEventListener('click', swallowClick, true), 0)
  }

  function swallowClick(event) {
    event.stopPropagation()
    event.preventDefault()
    window.removeEventListener('click', swallowClick, true)
  }

  function onHover(event) {
    if (drag) {
      return
    }
    const cell = headerCellOf(event.target)
    const onBorder = cell !== null && borderAt(cell, event.clientX) !== -1
    for (const c of headerCells()) {
      c.classList.toggle(HOVER_CLASS, onBorder && c === cell)
    }
  }

  // capture phase: runs before the listeners of DataTables and ColReorder on the header cells
  header.addEventListener('mousedown', onPointerDown, true)
  header.addEventListener('touchstart', onPointerDown, { capture: true, passive: false })
  header.addEventListener('mousemove', onHover)
  header.addEventListener('mouseleave', () => headerCells().forEach((c) => c.classList.remove(HOVER_CLASS)))

  // DataTables wrote its own widths into the <col> elements
  table.on('column-sizing', () => {
    if (resized) {
      applyShares()
    }
  })
  // the stored shares no longer add up for the new set of columns
  table.on('column-visibility', () => {
    resized = false
    tableNode.classList.remove(RESIZED_CLASS)
  })
}

exports.enableColumnResize = enableColumnResize
