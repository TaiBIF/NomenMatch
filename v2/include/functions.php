<?php

// backbone 整批更新：匯入中、還沒切換的 batch 列在 source-data/inactive_batches.txt（一行一個），
// 查詢時一律排除；由 workspace/source_batch.sh 維護
function inactive_batch_fq ($file = "./source-data/inactive_batches.txt") {
	static $fq = null;
	if ($fq !== null) return $fq;
	$batches = array();
	if (is_readable($file)) {
		foreach (file($file) as $line) {
			$b = trim($line);
			if (preg_match('/^[A-Za-z0-9_]+$/', $b)) $batches[] = $b;
		}
	}
	$fq = empty($batches) ? '' : '&fq=' . rawurlencode('-batch:(' . implode(' OR ', $batches) . ')');
	return $fq;
}

function read_src_conf ($file = "./source-data/sources.csv") {
	$lines = file($file);
	$ret = array();
	foreach ($lines as $line) {
		$line = trim($line, " \r\n,");
		$parts = explode("\t", $line);
		$ret[$parts[0]]['id'] = trim($parts[0], " \r\n,");
		$ret[$parts[0]]['name'] = trim($parts[1], " \r\n,");
		$ret[$parts[0]]['url_base'] = trim($parts[2], " \r\n,");
		$ret[$parts[0]]['citation'] = trim($parts[3], " \r\n,");
		$ret[$parts[0]]['url'] = trim($parts[4], " \r\n,");
		$ret[$parts[0]]['version'] = trim($parts[5], " \r\n,");
	}
	return $ret;
}


?>
