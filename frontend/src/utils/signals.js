export function getSignalColors(phase) {
  switch (phase) {
    case 0:
      return { ns: 'green', ew: 'red' };
    case 1:
      return { ns: 'yellow', ew: 'red' };
    case 2:
      return { ns: 'red', ew: 'red' };
    case 3:
      return { ns: 'red', ew: 'green' };
    case 4:
      return { ns: 'red', ew: 'yellow' };
    case 5:
      return { ns: 'red', ew: 'red' };
    default:
      return { ns: 'green', ew: 'red' };
  }
}
