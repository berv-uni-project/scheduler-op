from scheduler_api.file_validator import KIND_NO_COURSES, KIND_NO_ROOMS, validate_file

# urutan: hitungbaris(), bacakata(), convert meggnkan strtoxx()
# nama file testcase : 'masukan.txt'            
class Bacafile:
    # nf, nama file .txt masukan yg berada di saru direktori
    # return, jumlah baris dalam satu file .txt(dihitung jml \n + 1)
    def __init__(self):
        pass

    def hitungbaris(self, nf):
        f = open(nf, 'r')  # f, variable file
        s = f.read()  # s, var string
        count = 1  # count, hitung '\n'. 1 adl baris terakhir
        for i in range(len(s)):
            if s[i] == '\n':
                count += 1
        return count

    # f, file .txt yg sudah dibuka
    # mx, jml max huruf yang dibaca
    # return, satu 'kata' dari file txt
    def bacakata(self, f):
        kata = ''
        r = f.read(1)
        while (r == ';') or (r == '\n') or (r == ' '):
            r = f.read(1)
            # print(r)
        while (r != ';') and (r != '\n') and (r != '') and (r != ' '):
            kata += r
            r = f.read(1)
        return kata

    # s, str yg menunjukkan jam
    #    format 'jj.jj', tanpa spasi dll, yg digunakan 2 hrf pertama
    #    jam antara 7-18 (jam kuliah)
    # return, int hasil convert

    def strtojam(self, s):
        return int(s[0]) * 10 + int(s[1])

    # s, str yg menunjukkan hari(ada ','-nya)
    #    yg dibaca hanya angka satuan, yg lain diabaikan
    # return, hari dalam bentuk list of int
    def strtohari(self, s):
        hari = []  # hari, list of int, awal kosong
        for i in range(len(s)):
            if (s[i] == ',') or (s[i] == ' '):
                pass
            else:  # asumsi dapat angka
                hari.append(s[i])
        return hari

    def checkFormat(self, filename):
        # Deliberately lenient: a file whose only problems are "no rooms" and/or
        # "no courses" still passes here, so the Worker can report its own
        # 'rooms'/'courses' messages. JobRunner rejects such files through the
        # full validator before the Worker is ever started.
        lenient = {KIND_NO_ROOMS, KIND_NO_COURSES}
        return all(error.kind in lenient for error in validate_file(filename))

"""
# main, contoh
b = Bacafile()                      # b, class bacafile
f = open("Testcase.txt", 'r')           # f, var file txt
r = f.read()                        # r, str(isi dari f)
print(b.hitungbaris("Testcase.txt"))
f = open("Testcase.txt", 'r')
for ii in range(30):
    print(b.bacakata(f, len(r)))
b = Bacafile()
s = "neko;is;dead"
"""
