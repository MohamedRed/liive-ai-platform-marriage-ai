// Wait for every racing request before tearing down the emulator. Only log fixed labels and codes.
async function raceRequests(operation, requests) {
  const results = await Promise.allSettled(requests);
  const errors = results.filter(result => result.status === 'rejected');
  if (errors.length) {
    const codes = errors.map(({ reason }) => {
      if (reason?.code === 3 && /transaction is invalid or closed/i.test(reason.message)) return 'closed transaction';
      return Number.isInteger(reason?.code) ? 'gRPC ' + reason.code : 'request error';
    });
    throw new Error(operation + ' failed during concurrent requests (' + codes.join(', ') + ')');
  }
  return results.map(result => result.value);
}

module.exports = { raceRequests };
