#!/bin/bash

set -o pipefail

slug=${SLUG:?SLUG is required}
module=${MODULE:?MODULE is required}
sha=${SHA:?SHA is required}
order_file=${ORDER_FILE:-}
independent_runs=${INDEPENDENT_RUNS:-1}

tool_dir=/tool
repo_dir=/work/repo
out_dir=/out
m2_dir=/work/m2
home_dir=/work/home
settings=$tool_dir/aux/settings.xml
surefire_ext=$tool_dir/aux/surefire-changing-maven-extension-1.0-SNAPSHOT.jar

export HOME="$home_dir"
mkdir -p "$repo_dir" "$m2_dir" "$home_dir" "$out_dir"

mvn_base=(-B -s "$settings" -Dmaven.repo.local="$m2_dir")

clone_and_checkout() {
    if [ ! -d "$repo_dir/.git" ]; then
        git -C "$repo_dir" init --quiet
        git -C "$repo_dir" remote add origin "https://github.com/$slug.git"
    elif [ -z "$order_file" ] && [ "$(git -C "$repo_dir" rev-parse HEAD 2>/dev/null)" = "$sha" ]; then
        return 0
    elif [ "$independent_runs" != 1 ] && [ "$(git -C "$repo_dir" rev-parse HEAD 2>/dev/null)" = "$sha" ]; then
        return 0
    fi

    git -C "$repo_dir" checkout --quiet -f 2>/dev/null
    git -C "$repo_dir" clean -qxfd 2>/dev/null

    if ! git -C "$repo_dir" cat-file -e "${sha}^{commit}" 2>/dev/null; then
        git -C "$repo_dir" fetch --quiet --depth 1 origin "$sha" 2>"$out_dir/git.log" \
            || git -C "$repo_dir" fetch --quiet origin 2>>"$out_dir/git.log" \
            || return 1
    fi

    git -C "$repo_dir" checkout --quiet -f "$sha"
}

build_module() {
    if [ -d "$repo_dir/$module/target/test-classes" ]; then
        return 0
    fi

    mvn "${mvn_base[@]}" -f "$repo_dir" install -DskipTests -pl "$module" -am \
        > "$out_dir/compile.log" 2>&1

    [ -d "$repo_dir/$module/target/test-classes" ]
}

extract_tests() {
    local work_dir classpath_file tool_classes classpath

    work_dir=$(mktemp -d)
    classpath_file="$work_dir/classpath.txt"
    tool_classes="$work_dir/classes"

    mvn "${mvn_base[@]}" -q -f "$repo_dir" dependency:build-classpath \
        -pl "$module" \
        -Dmdep.outputFile="$classpath_file" \
        -Dmdep.includeScope=test \
        > "$work_dir/classpath.log" 2>&1 || {
        tail -n 40 "$work_dir/classpath.log" > "$out_dir/extract.log"
        rm -rf "$work_dir"
        return 1
    }

    mkdir -p "$tool_classes"
    javac -d "$tool_classes" "$tool_dir/scripts/GetTestList.java" > "$out_dir/javac.log" 2>&1 || {
        rm -rf "$work_dir"
        return 1
    }

    classpath="$repo_dir/$module/target/test-classes:$repo_dir/$module/target/classes:$(cat "$classpath_file"):$tool_classes"
    java -cp "$classpath" GetTestList "$repo_dir/$module/target/test-classes" "$out_dir/test_list.txt" \
        > "$out_dir/extract.log" 2>&1
    local status=$?
    rm -rf "$work_dir"
    return "$status"
}

run_order() {
    local reports_dir start_time end_time mvn_status report_count

    reports_dir="$out_dir/surefire-reports"
    rm -rf "$reports_dir"
    mkdir -p "$reports_dir"

    cp "$order_file" "$out_dir/order.txt"
    printf "%s\n" "$order_file" > "$out_dir/order_source.txt"

    cd "$repo_dir" || return 1

    start_time=$(date +%s.%N)
    mvn "${mvn_base[@]}" \
        -Dmaven.ext.class.path="$surefire_ext" \
        test -pl "$module" \
        -Dtest="$order_file" \
        -Dsurefire.runOrder=testorder \
        -Dsurefire.reportsDirectory="$reports_dir" \
        > "$out_dir/mvn.log" 2>&1
    mvn_status=$?
    end_time=$(date +%s.%N)
    printf "%s %s\n" "$start_time" "$end_time" > "$out_dir/wall_time.txt"

    if ! find "$reports_dir" -name '*.xml' | grep -q . \
            && [ -d "$repo_dir/$module/target/surefire-reports" ]; then
        cp -R "$repo_dir/$module/target/surefire-reports/." "$reports_dir/"
    fi

    report_count=$(find "$reports_dir" -name '*.xml' 2>/dev/null | wc -l | tr -d ' ')
    [ "$report_count" -gt 0 ] && grep -q "BUILD SUCCESS" "$out_dir/mvn.log"
}

hostname > "$out_dir/node.txt" 2>/dev/null
printf "%s\n" "$independent_runs" > "$out_dir/independent_run.txt"

if ! clone_and_checkout; then
    echo FAIL > "$out_dir/status"
    exit 1
fi

if ! build_module; then
    echo FAIL > "$out_dir/status"
    exit 1
fi

if [ -z "$order_file" ]; then
    if extract_tests && [ -s "$out_dir/test_list.txt" ]; then
        echo PASS > "$out_dir/status"
        exit 0
    fi
    echo FAIL > "$out_dir/status"
    exit 1
fi

if run_order; then
    echo PASS > "$out_dir/status"
    exit 0
fi

echo FAIL > "$out_dir/status"
exit 1
